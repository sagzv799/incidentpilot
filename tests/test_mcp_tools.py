from app.mcp.server import (
    list_services,
    get_service_metrics,
    get_service_logs
)


def test_list_services():
    services = list_services()
    assert "checkout-api" in services


def test_metrics():
    result = get_service_metrics("checkout-api")

    assert result["error_rate"] == 8.2
    assert result["status"] == "degraded"


def test_logs():
    result = get_service_logs("checkout-api")

    assert len(result["logs"]) == 3
