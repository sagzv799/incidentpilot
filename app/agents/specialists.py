import os

from langchain.agents import create_agent
from langchain_openai import ChatOpenAI


def build_agents(tools: list):
    model = ChatOpenAI(
        model=os.getenv(
            "OPENAI_MODEL",
            "gpt-4.1-mini"
        ),
        temperature=0
    )
    metrics_tools = [
        tool for tool in tools
        if tool.name == "get_service_metrics"
    ]

    logs_tools = [
        tool for tool in tools
        if tool.name == "get_service_logs"
    ]

    if not metrics_tools or not logs_tools:
        raise RuntimeError(
            "Required MCP tools were not discovered"
    )

    metrics_agent = create_agent(
        model=model,
        tools=metrics_tools,
        system_prompt="""
        You are a production performance engineer.

        You must use the metrics tool before analyzing.

        Analyze:
        - Error rates
        - Response latency
        - CPU utilization
        - Service health

        Explain what the metrics establish
        and what remains uncertain.

        Do not invent data.
        """
        )

    logs_agent = create_agent(
        model=model,
        tools=logs_tools,
        system_prompt="""
        You are a log investigation specialist.

        You must use the logs tool before analyzing.

        Identify:
        - Exceptions
        - Timeouts
        - Repeated errors
        - Possible failure mechanisms

        Distinguish evidence from hypotheses.
        Do not invent log entries.
        """
    )

    return model, metrics_agent, logs_agent
