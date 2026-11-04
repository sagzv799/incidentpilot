import asyncio
import json
import sys
from http import client

from dotenv import load_dotenv
from langchain_mcp_adapters.client import MultiServerMCPClient

from app.agents.investigator import PROJECT_ROOT
from app.agents.specialists import build_agents
from app.graphs.workflow import build_workflow


async def main():
    load_dotenv()

    client = MultiServerMCPClient({
        "telemetry": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "app.mcp.server"],
            "cwd": str(PROJECT_ROOT)
        }
    })

    tools = await client.get_tools()

    print("Connected MCP tools:")
    for tool in tools:
        print(f" {tool.name}")

    model, metrics_agent, logs_agent = build_agents(tools)

    workflow = build_workflow(
        tools=tools,
        model=model,
        metrics_agent=metrics_agent,
        logs_agent=logs_agent,
    )

    initial_state = {
        "incident_id": "INC-1001",
        "service_name": "checkout-api",
        "status": "new"
    }

    print("\nStarting investigation...\n")

    async for update in workflow.astream(
            initial_state,
            stream_mode="updates"
    ):
        for node_name, node_output in update.items():
            print(f"\nCompleted node: {node_name}")
            print(json.dumps(
                node_output,
                indent=2,
                default=str
            ))


if __name__ == "__main__":
    asyncio.run(main())