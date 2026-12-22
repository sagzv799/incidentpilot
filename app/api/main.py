import asyncio
import logging
from contextlib import asynccontextmanager, suppress
from typing import Any

from fastapi import APIRouter, FastAPI, HTTPException, Request
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg import AsyncConnection
from psycopg.rows import DictRow, dict_row
from psycopg_pool import AsyncConnectionPool
from sqlalchemy import text
from starlette.middleware.sessions import SessionMiddleware

from app.api.dashboard import add_dashboard
from app.api.routes import router
from app.auth.oidc import build_router
from app.config import ConfigurationError, Settings, get_settings
from app.db.database import make_session_factory, sqlalchemy_url
from app.db.migrate import is_current
from app.runtime import create_investigation_graph
from app.services.incidents import IncidentService
from app.services.worker import Worker

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings: Settings = app.state.settings
    settings.check_auth()
    database_url = settings.require_database_url()

    engine, session_factory = make_session_factory(sqlalchemy_url(database_url))
    try:
        async with engine.connect() as connection:
            if not await connection.run_sync(is_current):
                raise ConfigurationError(
                    "The database needs an update. Run: python -m app.db.migrate"
                )

        # A pool replaces dropped connections, for example after a database restart.
        async with AsyncConnectionPool(
            database_url,
            connection_class=AsyncConnection[DictRow],
            min_size=1,
            max_size=settings.worker.concurrency + 5,
            open=False,
            check=AsyncConnectionPool.check_connection,
            kwargs={
                "autocommit": True,
                "prepare_threshold": 0,
                "row_factory": dict_row,
            },
        ) as pool:
            graph = await create_investigation_graph(
                settings, AsyncPostgresSaver(pool), enable_approval=True
            )
            service = IncidentService(graph=graph, session_factory=session_factory)
            worker = asyncio.create_task(Worker(service, settings.worker).run())
            app.state.incident_service = service
            app.state.session_factory = session_factory
            app.state.worker = worker
            try:
                yield
            finally:
                worker.cancel()
                with suppress(asyncio.CancelledError):
                    await worker
    finally:
        await engine.dispose()


system = APIRouter()


@system.get("/health")
async def health():
    """The process is running."""
    return {"status": "ok"}


@system.get("/ready")
async def ready(request: Request):
    """The app can serve requests and run investigations."""
    try:
        async with request.app.state.session_factory() as session:
            await session.execute(text("SELECT 1"))
    except Exception as exc:
        logger.warning("Readiness check failed: %s", exc)
        raise HTTPException(503, "Database unavailable") from exc
    if request.app.state.worker.done():
        raise HTTPException(503, "Worker stopped")
    return {"status": "ready"}


@system.get("/auth/config", include_in_schema=False)
async def auth_config(request: Request):
    """What the sign-in page should offer."""
    return {"sso": request.app.state.settings.auth.oidc is not None}


@system.post("/auth/logout", include_in_schema=False, status_code=204)
async def logout(request: Request):
    if "session" in request.scope:
        request.session.clear()


def create_app(
    settings: Settings, oidc_client_options: dict[str, Any] | None = None
) -> FastAPI:
    app = FastAPI(
        title="IncidentPilot API",
        version="0.2.0",
        description="AI-powered incident investigation platform",
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.include_router(router)
    app.include_router(system)

    if oidc := settings.auth.oidc:
        public_url = str(settings.public_url).rstrip("/")
        app.add_middleware(
            SessionMiddleware,
            secret_key=oidc.session_secret.get_secret_value(),
            session_cookie="incidentpilot_session",
            max_age=int(oidc.session_hours * 3600),
            same_site="lax",
            https_only=settings.public_url.scheme == "https",
        )
        app.include_router(
            build_router(oidc, public_url, oidc_client_options or {})
        )
    # Last, because it answers every path that is left.
    add_dashboard(app)
    return app


app = create_app(get_settings())
