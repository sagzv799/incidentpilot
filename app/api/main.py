from contextlib import (
    AsyncExitStack,
    asynccontextmanager,
)

from fastapi import FastAPI
from langgraph.checkpoint.postgres.aio import (
    AsyncPostgresSaver,
)

from app.api.routes import router
from app.config import get_settings
from app.db.database import (
    Base,
    make_session_factory,
)
from app.runtime import create_investigation_graph
from app.services.incidents import IncidentService


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    settings.require_api_key()
    database_url = settings.require_database_url()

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

            graph = await create_investigation_graph(
                settings, checkpointer, enable_approval=True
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
