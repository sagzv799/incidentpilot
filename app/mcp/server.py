from functools import lru_cache
from typing import Any

from mcp.server import FastMCP

from app.config import get_settings
from app.telemetry.base import (
    LogsSource,
    MetricsSource,
    TelemetryError,
    check_service_name,
)
from app.telemetry.factory import build_logs, build_metrics

mcp = FastMCP("IncidentPilot Telemetry")


@lru_cache
def sources() -> tuple[MetricsSource, LogsSource]:
    telemetry = get_settings().telemetry
    return build_metrics(telemetry), build_logs(telemetry)


@mcp.tool()
async def list_services() -> list[str]:
    """List services available for investigation."""
    allowed = get_settings().telemetry.services
    return allowed or await sources()[0].list_services()


@mcp.tool()
async def get_service_metrics(service_name: str) -> dict[str, Any]:
    """Retrieve recent metrics, such as error rate and latency, for a service."""
    try:
        service = check_service_name(
            service_name, get_settings().telemetry.services
        )
        return {"service": service, **await sources()[0].metrics(service)}
    except TelemetryError as exc:
        return {"error": str(exc)}


@mcp.tool()
async def get_service_logs(service_name: str) -> dict[str, Any]:
    """Retrieve recent application logs for a service."""
    try:
        service = check_service_name(
            service_name, get_settings().telemetry.services
        )
        return {"service": service, **await sources()[1].logs(service)}
    except TelemetryError as exc:
        return {"error": str(exc)}


if __name__ == "__main__":
    mcp.run(transport="stdio")
