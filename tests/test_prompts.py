import asyncio
from datetime import UTC, datetime

from app.graphs.supervisor_graph import build_supervisor_graph
from tests.test_approval import (
    FakeAgent,
    FakeModel,
    FakePlanner,
    FakeRemediationPlanner,
    initial_state,
)


def test_every_model_call_is_told_the_current_date():
    calls = []

    def recording(fake):
        original = fake.ainvoke

        async def ainvoke(payload):
            calls.append(str(payload))
            return await original(payload)

        fake.ainvoke = ainvoke
        return fake

    model = recording(FakeModel())
    model.with_structured_output = (
        lambda schema, **kwargs: recording(FakeRemediationPlanner())
    )
    graph = build_supervisor_graph(
        model=model,
        metrics_agent=recording(FakeAgent("Elevated errors")),
        logs_agent=recording(FakeAgent("Connection timeouts")),
        planner=recording(FakePlanner()),
        enable_approval=True,
    )
    today = datetime.now(UTC).strftime("Current time: %Y-%m-%d")
    asyncio.run(graph.ainvoke(initial_state()))

    # Supervisor, two specialists, report and remediation.
    assert len(calls) == 5
    assert all(today in call for call in calls)
