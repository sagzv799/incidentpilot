"""Builds the investigation graph shared by the API and the command line."""

import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient

from app.agents.specialists import build_agents
from app.config import Settings
from app.graphs.supervisor_graph import build_supervisor_graph

PROJECT_ROOT = Path(__file__).resolve().parents[1]


async def load_tools():
    client = MultiServerMCPClient({
        "telemetry": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "app.mcp.server"],
            "cwd": str(PROJECT_ROOT),
        }
    })
    return await client.get_tools()


async def create_investigation_graph(
    settings: Settings,
    checkpointer=None,
    enable_approval: bool = False,
):
    model, metrics_agent, logs_agent = build_agents(
        await load_tools(), settings
    )
    return build_supervisor_graph(
        model=model,
        metrics_agent=metrics_agent,
        logs_agent=logs_agent,
        checkpointer=checkpointer,
        enable_approval=enable_approval,
        max_rounds=settings.investigation.max_rounds,
        actions=settings.remediation_actions,
        structured_output=settings.openai_structured_output,
    )
