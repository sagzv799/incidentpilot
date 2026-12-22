
from datetime import timedelta

from langgraph.types import Command
from sqlalchemy import case, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert

from app.auth.roles import Principal
from app.db.models import AuditEntry, Incident, utcnow

# Statuses that mean a worker has something to do.
ACTIVE = ("pending", "investigating", "resuming")


def _audit(
    actor: Principal, action: str, incident_id: str, **details
) -> AuditEntry:
    return AuditEntry(
        actor=actor.name[:255],
        actor_kind=actor.kind,
        action=action,
        incident_id=incident_id,
        details=details,
    )


def _owned(incident_id: str, worker_id: str):
    return Incident.id == incident_id, Incident.lease_owner == worker_id


class IncidentService:
    def __init__(self, graph, session_factory):
        self.graph = graph
        self.session_factory = session_factory

    @staticmethod
    def config(incident_id: str):
        return {
            "configurable": {
                "thread_id": incident_id
            }
        }

    async def create_incident(
        self,
        service_name: str,
        description: str,
        actor: Principal,
    ):
        async with self.session_factory() as session:
            incident = Incident(
                service_name=service_name,
                description=description,
                status="pending",
            )

            session.add(incident)
            await session.flush()
            session.add(_audit(
                actor, "incident.create", incident.id,
                service_name=service_name,
            ))
            await session.commit()
            await session.refresh(incident)

            return incident.id

    async def create_from_alert(
        self,
        service_name: str,
        description: str,
        actor: Principal,
        alert_key: str,
    ) -> str | None:
        """None if another request just created an incident for this alert."""
        async with self.session_factory() as session:
            incident_id = await session.scalar(
                insert(Incident)
                .values(
                    service_name=service_name,
                    description=description,
                    status="pending",
                    alert_key=alert_key,
                )
                .on_conflict_do_nothing(index_elements=["alert_key"])
                .returning(Incident.id)
            )
            if incident_id is not None:
                session.add(_audit(
                    actor, "incident.create", incident_id,
                    service_name=service_name, source="alertmanager",
                ))
            await session.commit()
            return incident_id

    async def alert_is_open(
        self, alert_key: str, reopen_after_hours: float
    ) -> bool:
        cutoff = utcnow() - timedelta(hours=reopen_after_hours)
        await self._update(
            Incident.alert_key == alert_key,
            Incident.created_at < cutoff,
            alert_key=None,
        )
        async with self.session_factory() as session:
            return await session.scalar(
                select(Incident.id).where(Incident.alert_key == alert_key)
            ) is not None

    async def close_alert(self, alert_key: str) -> bool:
        return await self._update(
            Incident.alert_key == alert_key, alert_key=None
        )

    async def count_recent_alerts(self) -> int:
        async with self.session_factory() as session:
            return await session.scalar(
                select(func.count())
                .select_from(AuditEntry)
                .where(
                    AuditEntry.at > utcnow() - timedelta(hours=1),
                    AuditEntry.action == "incident.create",
                    AuditEntry.details["source"].as_string() == "alertmanager",
                )
            ) or 0

    async def get_incident(self, incident_id: str):
        async with self.session_factory() as session:
            return await session.get(
                Incident,
                incident_id,
            )

    async def list_incidents(self):
        async with self.session_factory() as session:
            result = await session.execute(
                select(Incident)
                .order_by(Incident.created_at.desc())
                .limit(100)
            )
            return result.scalars().all()

    async def submit_decision(
        self,
        incident_id: str,
        decision: dict,
        actor: Principal,
    ) -> bool:
        """Queue a decision. False if someone else decided first."""
        return await self._update(
            Incident.id == incident_id,
            Incident.status == "awaiting_approval",
            audit=_audit(
                actor,
                "proposal.approve" if decision["approved"] else "proposal.reject",
                incident_id,
                reviewer=decision["reviewer"],
                reason=decision["reason"],
            ),
            status="resuming",
            decision=decision,
            attempts=0,
            lease_owner=None,
            lease_until=None,
        )

    async def retry(self, incident_id: str, actor: Principal) -> bool:
        """Queue a failed incident again. False if it hasn't failed."""
        return await self._update(
            Incident.id == incident_id,
            Incident.status == "failed",
            audit=_audit(actor, "incident.retry", incident_id),
            status=case(
                (Incident.decision.is_(None), "pending"),
                else_="resuming",
            ),
            error_message=None,
            attempts=0,
            lease_owner=None,
            lease_until=None,
        )

    async def claim_next(
        self,
        worker_id: str,
        lease_seconds: float,
        max_attempts: int,
    ) -> Incident | None:
        now = utcnow()
        async with self.session_factory() as session:
            incident = await session.scalar(
                select(Incident)
                .where(
                    Incident.status.in_(ACTIVE),
                    or_(
                        Incident.lease_until.is_(None),
                        Incident.lease_until < now,
                    ),
                )
                .order_by(Incident.created_at)
                .limit(1)
                # Two workers never pick the same row.
                .with_for_update(skip_locked=True)
            )
            if incident is None:
                return None

            if incident.attempts >= max_attempts:
                # Every attempt ended without reporting an error, so the
                # incident may be crashing its worker.
                incident.status = "failed"
                incident.error_message = (
                    f"Stopped after {incident.attempts} interrupted attempts"
                )
                incident.lease_owner = None
                incident.lease_until = None
            else:
                if incident.status == "pending":
                    incident.status = "investigating"
                incident.attempts += 1
                incident.lease_owner = worker_id
                incident.lease_until = now + timedelta(seconds=lease_seconds)

            await session.commit()
            await session.refresh(incident)
            claimed = incident.lease_owner == worker_id

        if claimed:
            return incident
        return await self.claim_next(worker_id, lease_seconds, max_attempts)

    async def renew(
        self, incident_id: str, worker_id: str, lease_seconds: float
    ) -> bool:
        return await self._update(
            *_owned(incident_id, worker_id),
            lease_until=utcnow() + timedelta(seconds=lease_seconds),
        )

    async def release(self, incident_id: str, worker_id: str) -> bool:
        """Hand work back without counting it as a failed attempt."""
        return await self._update(
            *_owned(incident_id, worker_id),
            attempts=Incident.attempts - 1,
            lease_owner=None,
            lease_until=None,
        )

    async def finish(
        self, incident_id: str, worker_id: str, status: str
    ) -> bool:
        return await self._update(
            *_owned(incident_id, worker_id),
            status=status,
            decision=None,
            error_message=None,
            attempts=0,
            lease_owner=None,
            lease_until=None,
        )

    async def record_failure(
        self,
        incident_id: str,
        worker_id: str,
        error: Exception,
        max_attempts: int,
        retry_seconds: float,
    ) -> bool:
        gave_up = Incident.attempts >= max_attempts
        return await self._update(
            *_owned(incident_id, worker_id),
            status=case((gave_up, "failed"), else_=Incident.status),
            error_message=f"{type(error).__name__}: {error}"[:1000],
            lease_owner=None,
            lease_until=case(
                (gave_up, None),
                else_=utcnow() + timedelta(seconds=retry_seconds),
            ),
        )

    async def list_audit_entries(self, before: int | None, limit: int):
        query = select(AuditEntry).order_by(AuditEntry.id.desc()).limit(limit)
        if before is not None:
            query = query.where(AuditEntry.id < before)
        async with self.session_factory() as session:
            return (await session.scalars(query)).all()

    async def _update(
        self, *conditions, audit: AuditEntry | None = None, **values
    ) -> bool:
        async with self.session_factory() as session:
            result = await session.execute(
                update(Incident)
                .where(*conditions)
                .values(updated_at=utcnow(), **values)
                .returning(Incident.id)
            )
            changed = result.scalar_one_or_none()
            # Saved together, so no change goes unrecorded.
            if changed is not None and audit is not None:
                session.add(audit)
            await session.commit()
            return changed is not None

    async def advance(self, incident: Incident) -> str:
        """Run the workflow until it finishes or needs a person.

        Continues from the last checkpoint if an earlier attempt was cut off.
        """
        config = self.config(incident.id)
        snapshot = await self.graph.aget_state(config)
        waiting = any(task.interrupts for task in snapshot.tasks)

        if not snapshot.values:
            await self.graph.ainvoke(
                {
                    "incident_id": incident.id,
                    "service_name": incident.service_name,
                    "description": incident.description,
                    "findings": [],
                    "rounds": 0,
                    "status": "new",
                },
                config=config,
            )
        elif waiting and incident.decision is not None:
            await self.graph.ainvoke(
                Command(resume=incident.decision),
                config=config,
            )
        elif snapshot.next and not waiting:
            await self.graph.ainvoke(None, config=config)

        snapshot = await self.graph.aget_state(config)
        if any(task.interrupts for task in snapshot.tasks):
            return "awaiting_approval"
        return snapshot.values.get("status", "completed")

    async def get_graph_state(self, incident_id: str):
        snapshot = await self.graph.aget_state(
            self.config(incident_id)
        )

        pending = [
            task_interrupt.value
            for task in snapshot.tasks
            for task_interrupt in task.interrupts
        ]

        return {
            "incident_id": incident_id,
            "status": snapshot.values.get(
                "status", "not_started"
            ),
            "values": snapshot.values,
            "next_nodes": list(snapshot.next),
            "pending_approvals": pending,
        }
