"""Builds the investigation graph shared by the API and the command line."""

import os
import sys
from pathlib import Path

from langchain_mcp_adapters.client import MultiServerMCPClient

from app.agents.specialists import build_agents
from app.config import Settings
from app.graphs.supervisor_graph import build_supervisor_graph

PROJECT_ROOT = Path(__file__).resolve().parents[1]


def telemetry_environment() -> dict[str, str]:
    # MCP passes almost no environment to a server unless told to.
    env = dict(os.environ)
    if path := env.get("INCIDENTPILOT_CONFIG"):
        # The server runs in another folder, so a relative path would break.
        env["INCIDENTPILOT_CONFIG"] = str(Path(path).resolve())
    # It needs none of the app's other secrets.
    return {
        name: value
        for name, value in env.items()
        if name.upper() not in ("OPENAI_API_KEY", "DATABASE_URL", "API_KEY")
        and not name.upper().startswith("AUTH__")
    }


async def load_tools():
    client = MultiServerMCPClient({
        "telemetry": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "app.mcp.server"],
            "cwd": str(PROJECT_ROOT),
            "env": telemetry_environment(),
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
