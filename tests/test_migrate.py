"""Replicas start together, so migrations must work when run side by side."""

import os
import subprocess
import sys
import uuid

import psycopg
import pytest
from sqlalchemy import make_url

URL = os.getenv("TEST_DATABASE_URL")
pytestmark = pytest.mark.skipif(not URL, reason="TEST_DATABASE_URL is not set")


def test_replicas_can_migrate_an_empty_database_together():
    name = f"migrate_{uuid.uuid4().hex}"
    url = make_url(URL).set(database=name).render_as_string(hide_password=False)
    with psycopg.connect(URL, autocommit=True) as admin:
        admin.execute(f'CREATE DATABASE "{name}"')
        replicas = []
        try:
            replicas = [
                subprocess.Popen(
                    [sys.executable, "-m", "app.db.migrate"],
                    env=os.environ | {"DATABASE_URL": url},
                )
                for _ in range(3)
            ]
            assert [replica.wait(timeout=30) for replica in replicas] == [0, 0, 0]
        finally:
            for replica in replicas:
                replica.kill()
                replica.wait()
            admin.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
