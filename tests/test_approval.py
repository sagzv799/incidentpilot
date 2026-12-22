
import asyncio
from types import SimpleNamespace

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from app.graphs.supervisor_graph import build_supervisor_graph
from app.graphs.supervisor_state import (
    InvestigationPlan,
    RemediationProposal,
)


class FakePlanner:
    async def ainvoke(self, prompt):
        return InvestigationPlan(
            tasks=["metrics", "logs"],
            reasoning="Gather telemetry."
        )


class FakeAgent:
    def __init__(self, response):
        self.response = response

    async def ainvoke(self, payload):
        return {
            "messages": [
                SimpleNamespace(content=self.response)
            ]
        }


class FakeRemediationPlanner:
    async def ainvoke(self, prompt):
        return RemediationProposal(
            action="investigate_database_pool",
            justification="Connection errors in logs",
            risk="low",
            expected_outcome="Identify pool exhaustion"
        )


class FakeModel:
    async def ainvoke(self, prompt):
        return SimpleNamespace(
            content="Database connection pool exhaustion."
        )

    def with_structured_output(self, schema, **kwargs):
        return FakeRemediationPlanner()


def make_graph():
    return build_supervisor_graph(
        model=FakeModel(),
        metrics_agent=FakeAgent("Elevated errors"),
        logs_agent=FakeAgent("Connection timeouts"),
        planner=FakePlanner(),
        checkpointer=InMemorySaver(),
        enable_approval=True,
    )


def initial_state():
    return {
        "incident_id": "TEST-APPROVAL",
        "service_name": "checkout-api",
        "findings": [],
        "rounds": 0,
    }


def test_approve_remediation():
    async def run():
        graph = make_graph()

        config = {
            "configurable": {
                "thread_id": "test-approve"
            }
        }

        # Execute until approval interrupt
        paused = await graph.ainvoke(
            initial_state(),
            config=config
        )

        assert "__interrupt__" in paused

        snapshot = await graph.aget_state(config)
        assert snapshot.values["status"] == "awaiting_approval"
        assert snapshot.next == ("approval_gate",)

        # Resume with approval
        result = await graph.ainvoke(
            Command(resume={
                "approved": True,
                "reviewer": "test-engineer",
                "reason": "Approved"
            }),
            config=config
        )

        assert result["status"] == "approved_not_executed"
        assert result["approval"]["approved"] is True
        assert result["remediation"]["risk"] == "low"

    asyncio.run(run())


def test_reject_remediation():
    async def run():
        graph = make_graph()

        config = {
            "configurable": {
                "thread_id": "test-reject"
            }
        }

        paused = await graph.ainvoke(
            initial_state(),
            config=config
        )

        assert "__interrupt__" in paused

        result = await graph.ainvoke(
            Command(resume={
                "approved": False,
                "reviewer": "test-engineer",
                "reason": "Needs more evidence"
            }),
            config=config
        )

        assert result["status"] == "rejected"
        assert result["approval"]["approved"] is False

    asyncio.run(run())
