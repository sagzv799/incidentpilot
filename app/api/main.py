
import os
import sys

from contextlib import (
    AsyncExitStack,
    asynccontextmanager,
)
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI

from langgraph.checkpoint.postgres.aio import (
    AsyncPostgresSaver,
)
from langchain_mcp_adapters.client import (
    MultiServerMCPClient,
)

from app.agents.specialists import build_agents
from app.graphs.supervisor_graph import (
    build_supervisor_graph,
)
from app.db.database import (
    Base,
    make_session_factory,
)
from app.db import models
from app.services.incidents import IncidentService
from app.api.routes import router


load_dotenv()

PROJECT_ROOT = Path(__file__).resolve().parents[2]


@asynccontextmanager
async def lifespan(app: FastAPI):
    database_url = os.environ["DATABASE_URL"]

    # SQLAlchemy needs an async PostgreSQL dialect.
    sqlalchemy_url = database_url.replace(
        "postgresql://",
        "postgresql+asyncpg://",
        1,
    )

    engine, session_factory = (
        make_session_factory(sqlalchemy_url)
    )

    async with AsyncExitStack() as stack:
        try:
            # Development only: create app tables.
            async with engine.begin() as conn:
                await conn.run_sync(
                    Base.metadata.create_all
                )

            # Start LangGraph PostgreSQL checkpointer.
            checkpointer = await stack.enter_async_context(
                AsyncPostgresSaver.from_conn_string(
                    database_url
                )
            )

            await checkpointer.setup()

            # Discover MCP tools.
            client = MultiServerMCPClient({
                "telemetry": {
                    "transport": "stdio",
                    "command": sys.executable,
                    "args": ["-m", "app.mcp.server"],
                    "cwd": str(PROJECT_ROOT),
                }
            })

            tools = await client.get_tools()

            model, metrics_agent, logs_agent = (
                build_agents(tools)
            )

            graph = build_supervisor_graph(
                model=model,
                metrics_agent=metrics_agent,
                logs_agent=logs_agent,
                checkpointer=checkpointer,
                enable_approval=True,
            )

            # Shared service available to API routes.
            app.state.incident_service = IncidentService(
                graph=graph,
                session_factory=session_factory,
            )

            yield

        finally:
            await engine.dispose()


app = FastAPI(
    title="IncidentPilot API",
    version="0.2.0",
    description=(
        "AI-powered incident investigation platform"
    ),
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/health")
async def health():
    return {"status": "ok"}
