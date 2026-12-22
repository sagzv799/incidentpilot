from typing import Any

import httpx
from pydantic import SecretStr

from app.telemetry.base import TelemetryError


class JsonApi:
    """Read-only client for a telemetry backend."""

    def __init__(
        self,
        name: str,
        url: str,
        token: SecretStr | None,
        headers: dict[str, str],
        timeout: float,
        transport: httpx.AsyncBaseTransport | None = None,
    ):
        self.name = name
        self.headers = dict(headers)
        if token is not None:
            self.headers["Authorization"] = f"Bearer {token.get_secret_value()}"
        self.url = url.rstrip("/")
        self.timeout = timeout
        self.transport = transport

    async def get(self, path: str, params: dict[str, Any]) -> Any:
        try:
            async with httpx.AsyncClient(
                headers=self.headers,
                timeout=self.timeout,
                transport=self.transport,
            ) as client:
                response = await client.get(self.url + path, params=params)
                response.raise_for_status()
                body = response.json()
        # Leave out details: they can contain internal hostnames.
        except httpx.HTTPStatusError as exc:
            raise TelemetryError(
                f"{self.name} returned HTTP {exc.response.status_code}"
            ) from exc
        except (httpx.HTTPError, ValueError) as exc:
            raise TelemetryError(
                f"{self.name} is unavailable ({type(exc).__name__})"
            ) from exc
        if not isinstance(body, dict) or body.get("status") != "success":
            raise TelemetryError(f"{self.name} rejected the query")
        return body.get("data")
