"""Serves the built dashboard, so one container runs the whole app."""

from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

DASHBOARD = Path(__file__).resolve().parents[2] / "frontend" / "dist"

HEADERS = {
    "Cache-Control": "no-cache",
    "Content-Security-Policy": (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; "
        "img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'"
    ),
    "Referrer-Policy": "same-origin",
    "X-Content-Type-Options": "nosniff",
}


def add_dashboard(app: FastAPI, folder: Path = DASHBOARD) -> None:
    """Do nothing if the dashboard isn't built, as in local development."""
    index = folder / "index.html"
    if not index.is_file():
        return
    files = {p.name: p for p in folder.iterdir() if p.is_file()}
    app.mount("/assets", StaticFiles(directory=folder / "assets"))

    @app.get("/{path:path}", include_in_schema=False)
    async def dashboard(path: str):
        if path.split("/")[0] in ("api", "auth"):
            raise HTTPException(404, "Not found")
        # Other paths are pages that the dashboard draws itself.
        return FileResponse(files.get(path, index), headers=HEADERS)
