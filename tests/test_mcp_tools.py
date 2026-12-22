import asyncio

from app.mcp.server import get_service_logs, get_service_metrics, list_services


def test_list_services():
    services = asyncio.run(list_services())
    assert "checkout-api" in services


def test_metrics():
    result = asyncio.run(get_service_metrics("checkout-api"))

    assert result["error_rate"] == 8.2
    assert result["status"] == "degraded"


def test_logs():
    result = asyncio.run(get_service_logs("checkout-api"))

    assert len(result["logs"]) == 3
