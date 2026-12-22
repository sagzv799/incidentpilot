
import asyncio
from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
import pytest

from app.api.main import app
from app.config import get_settings


@pytest.fixture(autouse=True)
def api_key(monkeypatch):
    monkeypatch.setenv("API_KEY", "test-api-key")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def sample_incident(incident_id="test-123"):
    now = datetime.now(UTC)

    return SimpleNamespace(
        id=incident_id,
        service_name="checkout-api",
        description="Checkout API errors increased",
        status="pending",
        error_message=None,
        created_at=now,
        updated_at=now,
    )


def test_api_requires_authentication():
    async def run():
        transport = httpx.ASGITransport(app=app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.get(
                "/api/v1/incidents"
            )

        assert response.status_code == 401

    asyncio.run(run())


def test_create_incident():
    async def run():
        fake_service = SimpleNamespace(
            create_incident=AsyncMock(
                return_value="test-123"
            ),
            get_incident=AsyncMock(
                return_value=sample_incident()
            ),
            run_investigation=AsyncMock(),
        )

        app.state.incident_service = fake_service

        transport = httpx.ASGITransport(app=app)

        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
        ) as client:
            response = await client.post(
                "/api/v1/incidents",
                headers={
                    "X-API-Key": "test-api-key"
                },
                json={
                    "service_name": "checkout-api",
                    "description": (
                        "Checkout API errors increased"
                    ),
                },
            )

        assert response.status_code == 202
        assert response.json()["id"] == "test-123"
        assert response.json()["status"] == "pending"

        fake_service.create_incident.assert_awaited_once()
        fake_service.run_investigation.assert_awaited_once()

    asyncio.run(run())


def test_services_are_listed_and_bad_names_refused():
    async def run():
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(
            transport=transport,
            base_url="http://test",
            headers={"X-API-Key": "test-api-key"},
        ) as client:
            services = await client.get("/api/v1/services")
            assert "checkout-api" in services.json()

            response = await client.post(
                "/api/v1/incidents",
                json={"service_name": 'a"} or up{', "description": "injection"},
            )
            assert response.status_code == 422

    asyncio.run(run())
