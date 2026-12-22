import re
from typing import Any, Protocol

SERVICE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,119}")


class TelemetryError(Exception):
    """A problem that is safe to show to the agent."""


class MetricsSource(Protocol):
    async def list_services(self) -> list[str]: ...

    async def metrics(self, service: str) -> dict[str, Any]: ...


class LogsSource(Protocol):
    async def logs(self, service: str) -> dict[str, Any]: ...


def check_service_name(service: str, allowed: list[str]) -> str:
    """Reject names that could change the meaning of a query.

    The agent chooses this value after reading untrusted logs, so it must never
    reach PromQL or LogQL unchecked.
    """
    if not SERVICE_NAME.fullmatch(service):
        raise TelemetryError("Invalid service name")
    if allowed and service not in allowed:
        raise TelemetryError("Service not found")
    return service
