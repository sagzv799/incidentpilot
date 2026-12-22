"""Queue tests. They need PostgreSQL: set TEST_DATABASE_URL to a throwaway database."""

import asyncio
import os
from types import SimpleNamespace

import pytest
from alembic.autogenerate import compare_metadata
from alembic.runtime.migration import MigrationContext
from langgraph.checkpoint.memory import InMemorySaver
from sqlalchemy import create_engine, text

from app.auth.roles import Principal, Role
from app.config import WorkerSettings, get_settings
from app.db import migrate as migrations
from app.db.database import Base, make_session_factory, sqlalchemy_url
from app.graphs.supervisor_graph import build_supervisor_graph
from app.services.incidents import IncidentService
from app.services.worker import Worker
from tests.test_approval import FakeAgent, FakeModel, FakePlanner

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")

FAST = WorkerSettings(
    poll_seconds=0.02, retry_seconds=0, lease_seconds=1, max_attempts=3
)


@pytest.fixture(scope="module", autouse=True)
def database():
    with pytest.MonkeyPatch.context() as patch:
        patch.setenv("DATABASE_URL", URL)
        get_settings.cache_clear()
        migrations.migrate()
        migrations.migrate()  # running it again must be harmless
        yield
    get_settings.cache_clear()


class Agent(FakeAgent):
    """Fails or hangs a set number of times, then answers."""

    def __init__(self, failures=0, hangs=0):
        super().__init__("Connection timeouts")
        self.failures, self.hangs, self.calls = failures, hangs, 0

    async def ainvoke(self, payload):
        self.calls += 1
        if self.calls <= self.hangs:
            await asyncio.sleep(3600)
        if self.calls <= self.failures:
            raise RuntimeError("model unavailable")
        return await super().ainvoke(payload)


def run(scenario, metrics=None, logs=None):
    async def main():
        engine, sessions = make_session_factory(sqlalchemy_url(URL))
        async with sessions() as session:
            await session.execute(text("DELETE FROM incidents"))
            await session.execute(text("DELETE FROM audit_log"))
            await session.commit()
        graph = build_supervisor_graph(
            model=FakeModel(),
            metrics_agent=metrics or Agent(),
            logs_agent=logs or Agent(),
            planner=FakePlanner(),
            checkpointer=InMemorySaver(),
            enable_approval=True,
        )
        try:
            await scenario(IncidentService(graph, sessions))
        finally:
            await engine.dispose()

    asyncio.run(main())


async def until(service, incident_id, status):
    async with asyncio.timeout(10):
        while True:
            incident = await service.get_incident(incident_id)
            if incident.status == status:
                return incident
            await asyncio.sleep(0.02)


async def stop(task):
    task.cancel()
    await asyncio.gather(task, return_exceptions=True)


SAM = Principal("sam@example.com", Role.APPROVER, "user")
APPROVE = {"approved": True, "reviewer": "sam", "reason": "ok"}


def test_models_match_migrations():
    engine = create_engine(sqlalchemy_url(URL))
    with engine.connect() as connection:
        context = MigrationContext.configure(
            connection,
            opts={"include_name": lambda name, kind, _: (
                kind != "table" or name in Base.metadata.tables
            )},
        )
        assert compare_metadata(context, Base.metadata) == []
        assert migrations.is_current(connection)
    engine.dispose()


def test_investigates_then_applies_one_decision():
    async def scenario(service):
        worker = asyncio.create_task(Worker(service, FAST).run())
        incident_id = await service.create_incident("checkout-api", "errors", SAM)
        await until(service, incident_id, "awaiting_approval")

        decisions = await asyncio.gather(
            *(service.submit_decision(incident_id, APPROVE, SAM) for _ in range(5))
        )
        assert decisions.count(True) == 1
        await until(service, incident_id, "approved_not_executed")
        await stop(worker)

        # The four decisions that lost are not recorded as made.
        entries = await service.list_audit_entries(before=None, limit=10)
        assert [entry.action for entry in entries] == [
            "proposal.approve", "incident.create",
        ]
        assert entries[0].actor == "sam@example.com"
        older = await service.list_audit_entries(before=entries[0].id, limit=10)
        assert [entry.action for entry in older] == ["incident.create"]

    run(scenario)


def test_each_incident_is_claimed_once():
    async def scenario(service):
        for number in range(10):
            await service.create_incident("checkout-api", f"incident {number}", SAM)
        claims = await asyncio.gather(
            *(service.claim_next(f"worker-{n}", 60, 3) for n in range(15))
        )
        ids = [claim.id for claim in claims if claim]
        assert len(ids) == len(set(ids))
        assert len(ids) >= 1

    run(scenario)


def test_failures_are_retried():
    async def scenario(service):
        worker = asyncio.create_task(Worker(service, FAST).run())
        incident_id = await service.create_incident("checkout-api", "errors", SAM)
        incident = await until(service, incident_id, "awaiting_approval")
        assert incident.error_message is None
        await stop(worker)

    run(scenario, logs=Agent(failures=2))


def test_gives_up_then_can_be_retried_by_a_person():
    async def scenario(service):
        worker = asyncio.create_task(Worker(service, FAST).run())
        incident_id = await service.create_incident("checkout-api", "errors", SAM)
        incident = await until(service, incident_id, "failed")
        assert "model unavailable" in incident.error_message

        assert await service.retry(incident_id, SAM)
        await until(service, incident_id, "awaiting_approval")
        assert not await service.retry(incident_id, SAM)
        await stop(worker)

    run(scenario, logs=Agent(failures=3))


def test_shutdown_hands_work_to_the_next_worker():
    logs = Agent(hangs=1)

    async def scenario(service):
        first = asyncio.create_task(Worker(service, FAST).run())
        incident_id = await service.create_incident("checkout-api", "errors", SAM)
        async with asyncio.timeout(5):
            while not logs.calls:
                await asyncio.sleep(0.02)
        await stop(first)
        incident = await service.get_incident(incident_id)
        assert (incident.lease_owner, incident.attempts) == (None, 0)

        second = asyncio.create_task(Worker(service, FAST).run())
        await until(service, incident_id, "awaiting_approval")
        await stop(second)

    run(scenario, logs=logs)


def test_expired_lease_is_taken_over_and_old_worker_is_ignored():
    async def scenario(service):
        incident_id = await service.create_incident("checkout-api", "errors", SAM)
        assert await service.claim_next("crashed", 0.05, 3)
        assert await service.claim_next("other", 60, 3) is None
        await asyncio.sleep(0.1)

        worker = asyncio.create_task(Worker(service, FAST).run())
        await until(service, incident_id, "awaiting_approval")
        assert not await service.finish(incident_id, "crashed", "failed")
        await stop(worker)

    run(scenario)


def test_incident_that_keeps_crashing_workers_is_stopped():
    async def scenario(service):
        incident_id = await service.create_incident("checkout-api", "errors", SAM)
        for _ in range(3):
            assert await service.claim_next("crashed", 0.01, 3)
            await asyncio.sleep(0.03)
        assert await service.claim_next("other", 60, 3) is None
        incident = await service.get_incident(incident_id)
        assert incident.status == "failed"
        assert "3 interrupted" in incident.error_message

    run(scenario)


def test_decision_survives_a_crash_after_the_workflow_used_it():
    async def scenario(service):
        incident = SimpleNamespace(
            id=await service.create_incident("checkout-api", "errors", SAM),
            service_name="checkout-api", description="errors", decision=None,
        )
        assert await service.advance(incident) == "awaiting_approval"
        incident.decision = APPROVE
        assert await service.advance(incident) == "approved_not_executed"
        assert await service.advance(incident) == "approved_not_executed"

    run(scenario)
