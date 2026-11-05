import asyncio
from types import SimpleNamespace

from app.graphs.supervisor_graph import (
    build_supervisor_graph
)
from app.graphs.supervisor_state import (
    InvestigationPlan
)

class FakePlanner:
    def __init__(self, plans):
        self.plans = plans
        self.calls = 0

    async def ainvoke(self, prompt):
        index = min(
            self.calls,
            len(self.plans) - 1
        )
        self.calls += 1
        return self.plans[index]


class FakeAgent:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    async def ainvoke(self, payload):
        self.calls += 1
        return {
            "messages": [
                SimpleNamespace(
                    content=self.response
                )
            ]
        }


class FakeModel:
    def __init__(self):
        self.calls = 0

    async def ainvoke(self, prompt):
        self.calls += 1
        return SimpleNamespace(
            content="Likely database pool exhaustion."
        )


def test_parallel_specialists():
    async def run():
        planner = FakePlanner([
            InvestigationPlan(
                tasks=["metrics", "logs"],
                reasoning="Collect both evidence types."
            )
        ])

        metrics = FakeAgent(
            "High latency and error rate"
        )
        logs = FakeAgent(
            "Database pool exhausted"
        )
        model = FakeModel()

        graph = build_supervisor_graph(
            model=model,
            metrics_agent=metrics,
            logs_agent=logs,
            planner=planner,
        )

        result = await graph.ainvoke({
            "incident_id": "TEST-101",
            "service_name": "checkout-api",
            "findings": [],
            "rounds": 0,
        })

        assert result["status"] == "completed"
        assert len(result["findings"]) == 2

        assert metrics.calls == 1
        assert logs.calls == 1
        assert model.calls == 1

        specialties = {
            f["specialty"]
            for f in result["findings"]
        }
        assert specialties == {"metrics", "logs"}

    asyncio.run(run())


def test_sequential_investigation():
    async def run():
        planner = FakePlanner([
            InvestigationPlan(
                tasks=["metrics"],
                reasoning="Check performance first."
            ),
            InvestigationPlan(
                tasks=["logs"],
                reasoning="Need error details."
            ),
        ])

        metrics = FakeAgent("Errors elevated")
        logs = FakeAgent("Database timeouts")
        model = FakeModel()

        graph = build_supervisor_graph(
            model=model,
            metrics_agent=metrics,
            logs_agent=logs,
            planner=planner,
        )

        result = await graph.ainvoke({
            "incident_id": "TEST-102",
            "service_name": "checkout-api",
            "findings": [],
            "rounds": 0,
        })

        assert result["status"] == "completed"
        assert len(result["findings"]) == 2
        assert result["rounds"] == 2

        assert metrics.calls == 1
        assert logs.calls == 1

    asyncio.run(run())


def test_no_tasks_ends_investigation():
    async def run():
        planner = FakePlanner([
            InvestigationPlan(
                tasks=[],
                reasoning="No investigation required."
            )
        ])

        metrics = FakeAgent("Unused")
        logs = FakeAgent("Unused")
        model = FakeModel()

        graph = build_supervisor_graph(
            model=model,
            metrics_agent=metrics,
            logs_agent=logs,
            planner=planner,
        )

        result = await graph.ainvoke({
            "incident_id": "TEST-103",
            "service_name": "checkout-api",
            "findings": [],
            "rounds": 0,
        })

        assert result["status"] == "insufficient_evidence"
        assert metrics.calls == 0
        assert logs.calls == 0
        assert model.calls == 0

    asyncio.run(run())
