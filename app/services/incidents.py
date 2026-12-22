
import logging

from langgraph.types import Command
from sqlalchemy import select, update

from app.db.models import Incident

logger = logging.getLogger(__name__)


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
    ):
        async with self.session_factory() as session:
            incident = Incident(
                service_name=service_name,
                description=description,
                status="pending",
            )

            session.add(incident)
            await session.commit()
            await session.refresh(incident)

            return incident.id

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

    async def set_status(
        self,
        incident_id: str,
        status: str,
        error_message: str | None = None,
    ):
        async with self.session_factory() as session:
            incident = await session.get(
                Incident,
                incident_id,
            )

            if incident is None:
                raise ValueError("Incident not found")

            incident.status = status
            incident.error_message = error_message
            await session.commit()

    async def claim_status(
        self,
        incident_id: str,
        expected: str,
        new_status: str,
    ) -> bool:
        # Atomic conditional update prevents two requests
        # from claiming the same status transition.
        async with self.session_factory() as session:
            result = await session.execute(
                update(Incident)
                .where(
                    Incident.id == incident_id,
                    Incident.status == expected,
                )
                .values(status=new_status)
                .returning(Incident.id)
            )
            claimed = result.scalar_one_or_none()
            await session.commit()
            return claimed is not None

    async def sync_graph_result(
        self,
        incident_id: str,
    ):
        snapshot = await self.graph.aget_state(
            self.config(incident_id)
        )

        if snapshot.next:
            next_status = (
                "awaiting_approval"
                if any(task.interrupts for task in snapshot.tasks)
                else "paused"
            )
        else:
            next_status = snapshot.values.get(
                "status",
                "completed",
            )

        await self.set_status(
            incident_id,
            next_status,
        )

    async def run_investigation(
        self,
        incident_id: str,
        service_name: str,
        description: str = "",
    ):
        try:
            initial_state = {
                "incident_id": incident_id,
                "service_name": service_name,
                "description": description,
                "findings": [],
                "rounds": 0,
                "status": "new",
            }

            await self.graph.ainvoke(
                initial_state,
                config=self.config(incident_id),
            )

            await self.sync_graph_result(incident_id)

        except Exception as exc:
            logger.exception(
                "Investigation failed: %s",
                incident_id,
            )
            await self.set_status(
                incident_id,
                "failed",
                str(exc)[:1000],
            )

    async def resume_investigation(
        self,
        incident_id: str,
        decision: dict,
    ):
        try:
            await self.graph.ainvoke(
                Command(resume=decision),
                config=self.config(incident_id),
            )

            await self.sync_graph_result(incident_id)

        except Exception as exc:
            logger.exception(
                "Resume failed: %s",
                incident_id,
            )
            await self.set_status(
                incident_id,
                "failed",
                str(exc)[:1000],
            )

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
