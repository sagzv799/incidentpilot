from alembic import context
from sqlalchemy import create_engine

from app.config import get_settings
from app.db import models  # noqa: F401  (registers the tables)
from app.db.database import Base, sqlalchemy_url


def run() -> None:
    engine = create_engine(sqlalchemy_url(get_settings().require_database_url()))
    with engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=Base.metadata,
            # LangGraph manages its own checkpoint tables in the same database.
            include_name=lambda name, kind, _: (
                kind != "table" or name in Base.metadata.tables
            ),
        )
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline migrations are not supported.")
run()
