import asyncio
import sys

from dotenv import load_dotenv
from langchain_mcp_adapters.client import MultiServerMCPClient

from app.agents.investigator import PROJECT_ROOT
from app.agents.specialists import build_agents
from app.graphs.supervisor_graph import build_supervisor_graph


async def main():
    load_dotenv()

    client = MultiServerMCPClient({
        "telemetry": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "app.mcp.server"],
            "cwd": str(PROJECT_ROOT),
        }
    })

    tools = await client.get_tools()

    print("Available MCP tools")
    for tool in tools:
        print(f"  - {tool.name}")

    # Reuse specialist agents
    model, metrics_agent, logs_agent = build_agents(
        tools
    )

    # Build the new supervisor workflow
    graph = build_supervisor_graph(
        model=model,
        metrics_agent=metrics_agent,
        logs_agent=logs_agent,
    )

    initial_state = {
        "incident_id": "INC-1002",
        "service_name": "checkout-api",
        "findings": [],
        "rounds": 0,
        "status": "new",
    }

    print("\nStarting supervisor investigation...\n")


    # Stream node updates in real time
    async for update in graph.astream(
            initial_state,
            stream_mode="updates",
    ):
        for node_name, output in update.items():
            print(f"\n===== {node_name} =====")

            if node_name == "supervisor":
                print("Tasks:", output.get("tasks"))
                print(
                    "Reason:",
                    output.get("reasoning")
                )

            elif node_name == "worker":
                for finding in output["findings"]:
                    print(
                        "Specialist:",
                        finding["specialty"]
                    )
                    print(
                        "Analysis:",
                        finding["analysis"]
                    )

            elif node_name == "finalize":
                print(output["report"])
                print("Status:", output["status"])

if __name__ == "__main__":
    asyncio.run(main())