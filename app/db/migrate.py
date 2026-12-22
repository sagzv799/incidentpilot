"""Prepare or upgrade the database: `python -m app.db.migrate`.

Safe to run from several places at once: a database lock makes them take turns.
"""

import time
from pathlib import Path

import psycopg
from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory
from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import Connection

from app.config import get_settings

ALEMBIC_INI = Path(__file__).resolve().parents[2] / "alembic.ini"
LOCK_ID = 727_401_922


def migrate() -> None:
    url = get_settings().require_database_url()
    with psycopg.connect(url, autocommit=True) as lock:
        # Ask repeatedly rather than wait inside a query. LangGraph's setup uses
        # CREATE INDEX CONCURRENTLY, which waits for every open query, so a
        # waiting copy would block the one that holds the lock forever.
        while not _try_lock(lock):
            time.sleep(1)
        command.upgrade(Config(str(ALEMBIC_INI)), "head")
        with PostgresSaver.from_conn_string(url) as checkpointer:
            checkpointer.setup()


def _try_lock(connection: psycopg.Connection) -> bool:
    row = connection.execute(
        "SELECT pg_try_advisory_lock(%s)", (LOCK_ID,)
    ).fetchone()
    return bool(row and row[0])


def is_current(connection: Connection) -> bool:
    head = ScriptDirectory.from_config(Config(str(ALEMBIC_INI))).get_current_head()
    return MigrationContext.configure(connection).get_current_revision() == head


if __name__ == "__main__":
    migrate()
    print("Database is up to date.")
