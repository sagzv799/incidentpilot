import asyncio

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from app.config import LokiSettings, PrometheusSettings, TelemetrySettings
from app.telemetry.base import TelemetryError, check_service_name
from app.telemetry.factory import build_logs, build_metrics
from app.telemetry.http import JsonApi
from app.telemetry.loki import LokiLogs
from app.telemetry.prometheus import PrometheusMetrics


def api(handler, token=None):
    return JsonApi(
        "Backend", "http://backend/", token, {"X-Scope-OrgID": "team"}, 5,
        httpx.MockTransport(handler),
    )


def ok(result):
    return httpx.Response(200, json={"status": "success", "data": {"result": result}})


def prometheus(handler, queries):
    settings = PrometheusSettings(url="http://backend", queries=queries)
    return PrometheusMetrics(settings, 60, api(handler, SecretStr("t0ken")))


def loki(handler, **options):
    return LokiLogs(LokiSettings(url="http://backend", **options), 60, api(handler))


@pytest.mark.parametrize("name", ['a"} or vector(1) #', "", "a b", "../x{", "a\n"])
def test_service_names_cannot_inject_queries(name):
    with pytest.raises(TelemetryError):
        check_service_name(name, [])


def test_allowed_services_are_enforced():
    assert check_service_name("checkout-api", ["checkout-api"]) == "checkout-api"
    with pytest.raises(TelemetryError):
        check_service_name("payroll", ["checkout-api"])


def test_prometheus_summarizes_and_keeps_partial_results():
    seen = []

    def handler(request):
        seen.append(request)
        if "broken" in request.url.params["query"]:
            return httpx.Response(500)
        return ok([{"metric": {}, "values": [[1, "1"], [2, "NaN"], [3, "5"]]}])

    result = asyncio.run(prometheus(handler, {
        "errors": 'rate(x{service="$service",path=~"/a$"}[5m])',
        "bad": "broken",
    }).metrics("checkout-api"))

    assert seen[0].url.params["query"] == (
        'rate(x{service="checkout-api",path=~"/a$"}[5m])'
    )
    assert seen[0].headers["Authorization"] == "Bearer t0ken"
    assert seen[0].headers["X-Scope-OrgID"] == "team"
    errors = result["metrics"]["errors"][0]
    assert (errors["latest"], errors["min"], errors["average"]) == (5, 1, 3)
    assert result["metrics"]["bad"] == {"error": "Backend returned HTTP 500"}


def test_unreachable_backend_does_not_leak_its_address():
    def handler(request):
        raise httpx.ConnectError("cannot reach prom.internal.example")

    with pytest.raises(TelemetryError) as error:
        asyncio.run(prometheus(handler, {"up": "up"}).metrics("a"))
    assert "internal" not in str(error.value)


def test_loki_orders_lines_and_removes_secrets():
    lines = [
        ["3000000000", "ERROR login failed password=hunter2 user=sam"],
        ["1000000000", "WARN Authorization: Bearer abcdefghijk123"],
        ["2000000000", "ERROR postgres://app:s3cret@db/app customer cust_991"],
    ]
    result = asyncio.run(loki(
        lambda request: ok([{"stream": {}, "values": lines}]),
        redact_patterns=[r"cust_\d+"],
    ).logs("checkout-api"))

    text = "\n".join(result["logs"])
    assert [line[:20] for line in result["logs"]] == [
        "1970-01-01T00:00:01Z", "1970-01-01T00:00:02Z", "1970-01-01T00:00:03Z",
    ]
    for secret in ("hunter2", "abcdefghijk123", "s3cret", "cust_991"):
        assert secret not in text
    assert "user=sam" in text and "@db/app" in text


def test_real_and_simulated_data_are_never_mixed():
    demo = TelemetrySettings()
    assert asyncio.run(build_metrics(demo).metrics("checkout-api"))["error_rate"]

    only_metrics = TelemetrySettings(prometheus={"url": "http://prom"})
    with pytest.raises(TelemetryError, match="No log source"):
        asyncio.run(build_logs(only_metrics).logs("checkout-api"))


def test_invalid_redaction_pattern_is_rejected():
    with pytest.raises(ValidationError, match="invalid pattern"):
        LokiSettings(url="http://loki", redact_patterns=["("])
