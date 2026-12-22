import asyncio

from app.config import get_settings
from app.runtime import create_investigation_graph


async def main():
    graph = await create_investigation_graph(get_settings())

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
