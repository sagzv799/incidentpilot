import asyncio

import httpx
from fastapi import FastAPI

from app.api.dashboard import add_dashboard


def test_pages_load_but_api_paths_do_not(tmp_path):
    (tmp_path / "assets").mkdir()
    (tmp_path / "assets" / "app.js").write_text("js")
    (tmp_path / "index.html").write_text("page")
    (tmp_path.parent / "secret.txt").write_text("secret")
    app = FastAPI()
    add_dashboard(app, tmp_path)

    async def run():
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            page = await client.get("/incidents/123")
            assert page.text == "page"
            assert "frame-ancestors 'none'" in page.headers["Content-Security-Policy"]
            assert (await client.get("/assets/app.js")).text == "js"
            assert (await client.get("/api/v1/unknown")).status_code == 404
            assert "secret" not in (await client.get("/%2e%2e/secret.txt")).text

    asyncio.run(run())


def test_api_works_without_a_built_dashboard(tmp_path):
    app = FastAPI()
    before = len(app.routes)
    add_dashboard(app, tmp_path)
    assert len(app.routes) == before
