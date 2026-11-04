import asyncio
from types import SimpleNamespace

from app.graphs.workflow import build_workflow


class FakeMetricsTool:
    name = "get_service_metrics"

    async def ainvoke(self, args):
        service = args["service_name"]
        return {
            "service": service,
            "status": "degraded" if service == "checkout-api" else "healthy",
            "error_rate": 8.2 if service == "checkout-api" else 0.1,
            "latency_p95_ms": 1900 if service == "checkout-api" else 95,
            "cpu_percent": 82 if service == "checkout-api" else 25
        }


class FakeAgent:
    def __init__(self, response):
        self.response = response
        self.calls = 0

    async def ainvoke(self, args):
        self.calls += 1
        return {
            "messages": [
                SimpleNamespace(content=self.response)
            ]
        }


class FakeModel:
    def __init__(self):
        self.calls = 0

    async def ainvoke(self, prompt):
        self.calls += 1
        return SimpleNamespace(
            content="Likely database connection pool exhaustion"
        )


def test_degraded_service():
    async def run():
        metrics = FakeAgent("High error rate")
        logs = FakeAgent("Connection pool exhausted")
        model = FakeModel()

        graph = build_workflow(
            tools=[FakeMetricsTool()],
            model=model,
            metrics_agent=metrics,
            logs_agent=logs
        )

        result = await graph.ainvoke({
            "incident_id": "TEST-001",
            "service_name": "checkout-api"
        })

        assert result["status"] == "investigation_complete"
        assert result["severity"] == "high"
        assert "High error rate" in result["metrics_analysis"]
        assert "Connection pool" in result["logs_analysis"]
        assert metrics.calls == 1
        assert logs.calls == 1
        assert model.calls == 1

    asyncio.run(run())


def test_healthy_service_skips_agents():
    async def run():
        metrics = FakeAgent("Should not run")
        logs = FakeAgent("Should not run")
        model = FakeModel()

        graph = build_workflow(
            tools=[FakeMetricsTool()],
            model=model,
            metrics_agent=metrics,
            logs_agent=logs
        )

        result = await graph.ainvoke({
            "incident_id": "TEST-002",
            "service_name": "payment-api"
        })

        assert result["status"] == "no_incident"
        assert metrics.calls == 0
        assert logs.calls == 0
        assert model.calls == 0

    asyncio.run(run())
