import asyncio
import os
import sys

from pathlib import Path
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_openai import ChatOpenAI
from langchain_mcp_adapters.client import MultiServerMCPClient


load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]


async def main():

    # 1. Connect to our MCP server
    client = MultiServerMCPClient({
        "telemetry": {
            "transport": "stdio",
            "command": sys.executable,
            "args": ["-m", "app.mcp.server"],
            "cwd": str(PROJECT_ROOT)
        }
    })

    # 2. Discover tools automatically
    tools = await client.get_tools()

    print("Discovered MCP tools:")
    for tool in tools:
        print(f"- {tool.name}")

    # 3. Configure our LLM
    model = ChatOpenAI(
        model=os.getenv("OPENAI_MODEL", "gpt-4.1-mini"),
        temperature=0
    )

    # 4. Create the agent
    agent = create_agent(
        model=model,
        tools=tools,
        system_prompt="""
        You are a senior site reliability engineer.

        Your responsibilities:
        - Investigate production incidents
        - Retrieve service metrics through MCP tools
        - Analyze application logs
        - Identify possible root causes
        - Recommend safe remediation steps

        Never invent telemetry.

        Clearly distinguish evidence from hypotheses.
        Do not execute remediation actions.
        """
    )

    # 5. Execute a user request
    result = await agent.ainvoke({
        "messages": [
            {
                "role": "user",
                "content": (
                    "Investigate checkout-api. "
                    "Find the likely root cause "
                    "of the elevated error rate."
                )
            }
        ]
    })

    for message in result["messages"]:
        print(f"\nMessage type: {message.type}")

        if getattr(message, "tool_calls", None):
            print("Tool calls:", message.tool_calls)

        print("Content:", message.content)

    # 6. Print final answer
    # print("\nInvestigation Result:\n")
    # print(result["messages"][-1].content)


if __name__ == "__main__":
    asyncio.run(main())
