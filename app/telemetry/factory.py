from app.config import TelemetrySettings
from app.telemetry.base import LogsSource, MetricsSource, TelemetryError
from app.telemetry.demo import DemoTelemetry
from app.telemetry.http import JsonApi
from app.telemetry.loki import LokiLogs
from app.telemetry.prometheus import PrometheusMetrics


class NotConfigured:
    """Stands in for a missing source, so real and simulated data never mix."""

    async def list_services(self) -> list[str]:
        raise TelemetryError("No metrics source is configured")

    async def metrics(self, service: str) -> dict:
        raise TelemetryError("No metrics source is configured")

    async def logs(self, service: str) -> dict:
        raise TelemetryError("No log source is configured")


def build_metrics(settings: TelemetrySettings) -> MetricsSource:
    config = settings.prometheus
    if config is None:
        return DemoTelemetry() if settings.is_demo else NotConfigured()
    api = JsonApi(
        "Prometheus", str(config.url), config.token, config.headers,
        settings.timeout_seconds,
    )
    return PrometheusMetrics(config, settings.lookback_minutes, api)


def build_logs(settings: TelemetrySettings) -> LogsSource:
    config = settings.loki
    if config is None:
        return DemoTelemetry() if settings.is_demo else NotConfigured()
    api = JsonApi(
        "Loki", str(config.url), config.token, config.headers,
        settings.timeout_seconds,
    )
    return LokiLogs(config, settings.lookback_minutes, api)
