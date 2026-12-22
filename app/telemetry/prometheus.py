import math
import time
from string import Template
from typing import Any

from app.config import PrometheusSettings
from app.telemetry.base import TelemetryError
from app.telemetry.http import JsonApi

MAX_SERIES = 5
POINTS = 12


class PrometheusMetrics:
    def __init__(self, settings: PrometheusSettings, lookback_minutes: int, api: JsonApi):
        self.settings = settings
        self.window = lookback_minutes * 60
        self.api = api

    async def list_services(self) -> list[str]:
        label = self.settings.service_label
        return await self.api.get(f"/api/v1/label/{label}/values", {})

    async def metrics(self, service: str) -> dict[str, Any]:
        end = time.time()
        results: dict[str, Any] = {}
        failures = 0
        for name, query in self.settings.queries.items():
            try:
                data = await self.api.get(
                    "/api/v1/query_range",
                    {
                        # safe_substitute leaves the `$` in regular expressions.
                        "query": Template(query).safe_substitute(service=service),
                        "start": end - self.window,
                        "end": end,
                        "step": max(self.window // POINTS, 15),
                    },
                )
                results[name] = summarize(data["result"])
            except TelemetryError as exc:
                failures += 1
                results[name] = {"error": str(exc)}
        if failures == len(results):
            raise TelemetryError("Every Prometheus query failed")
        return {"window_minutes": self.window // 60, "metrics": results}


def summarize(series: list[dict[str, Any]]) -> Any:
    """Shrink time series to what an agent needs to spot a change."""
    summaries = []
    for item in series[:MAX_SERIES]:
        values = [float(value) for _, value in item["values"]]
        values = [round(v, 4) for v in values if math.isfinite(v)]
        if values:
            summaries.append({
                "labels": item["metric"],
                "latest": values[-1],
                "average": round(sum(values) / len(values), 4),
                "min": min(values),
                "max": max(values),
                "oldest_to_newest": values,
            })
    if not summaries:
        return "no data"
    if len(series) > MAX_SERIES:
        return {"series": summaries, "series_omitted": len(series) - MAX_SERIES}
    return summaries
