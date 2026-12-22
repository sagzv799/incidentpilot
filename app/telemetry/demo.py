"""Simulated telemetry, so people can try IncidentPilot without connecting anything."""

from typing import Any

from app.mcp.data import LOGS, SERVICES
from app.telemetry.base import TelemetryError


class DemoTelemetry:
    async def list_services(self) -> list[str]:
        return list(SERVICES)

    async def metrics(self, service: str) -> dict[str, Any]:
        if service not in SERVICES:
            raise TelemetryError("Service not found")
        return dict(SERVICES[service])

    async def logs(self, service: str) -> dict[str, Any]:
        if service not in LOGS:
            raise TelemetryError("Service not found")
        return {"logs": list(LOGS[service])}
