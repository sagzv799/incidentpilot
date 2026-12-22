import asyncio
from datetime import timedelta
from unittest.mock import patch

from app.auth.roles import Principal, Role
from app.config import AlertSettings
from app.db.models import utcnow
from app.services.alerts import AlertmanagerPayload, describe, handle_alerts
from tests.test_auth import with_client
from tests.test_worker import database, pytestmark, run  # noqa: F401

KEY = Principal("alertmanager", Role.RESPONDER, "api_key")


def payload(*alerts, group="g1"):
    return AlertmanagerPayload(groupKey=group, alerts=[
        {
            "status": status,
            "labels": {"alertname": "HighErrors", "severity": "page"}
            | ({"service": service} if service else {}),
            "annotations": {"summary": "Errors above 5%"},
            "startsAt": "2026-12-22T10:00:00Z",
        }
        for status, service in alerts
    ])


def test_repeats_are_grouped_until_the_alert_resolves():
    async def scenario(service):
        async def send(*alerts, group="g1", **options):
            return await handle_alerts(
                payload(*alerts, group=group), service,
                AlertSettings(**options), KEY,
            )

        first = await send(("firing", "checkout-api"), ("firing", "payment-api"),
                           ("firing", None), ("firing", 'x"} or up{'))
        assert (len(first.created), first.skipped) == (2, 2)
        incident = await service.get_incident(first.created[0])
        assert "HighErrors (severity page" in incident.description

        # Alertmanager can send the same alert to several copies at once.
        repeats = await asyncio.gather(
            *(send(("firing", "checkout-api")) for _ in range(5))
        )
        assert all(r.created == [] and r.already_open == 1 for r in repeats)
        assert len((await send(("firing", "checkout-api"), group="g2")).created) == 1

        assert (await send(("resolved", "checkout-api"))).resolved == 1
        assert len((await send(("firing", "checkout-api"))).created) == 1

    run(scenario)


def test_simultaneous_first_alerts_create_one_incident():
    async def scenario(service):
        results = await asyncio.gather(*(
            handle_alerts(
                payload(("firing", "checkout-api")), service, AlertSettings(), KEY
            ) for _ in range(5)
        ))
        assert sum(len(r.created) for r in results) == 1

    run(scenario)


def test_hourly_limit_and_long_running_alerts():
    async def scenario(service):
        settings = AlertSettings(max_per_hour=1)
        firing = payload(("firing", "checkout-api"))
        assert len((await handle_alerts(firing, service, settings, KEY)).created) == 1
        other = payload(("firing", "payment-api"))
        assert (await handle_alerts(other, service, settings, KEY)).skipped == 1

        tomorrow = utcnow() + timedelta(hours=25)
        with patch("app.services.incidents.utcnow", lambda: tomorrow):
            again = await handle_alerts(firing, service, settings, KEY)
        assert len(again.created) == 1

    run(scenario)


def test_long_descriptions_are_cut():
    alerts = payload(*[("firing", "a")] * 500).alerts
    assert len(describe(alerts)) == 5000


def test_webhook_needs_a_responder_key():
    async def scenario(client, service):
        async def post(role):
            return await client.post(
                "/api/v1/webhooks/alertmanager",
                headers={"Authorization": f"Bearer {role}"},
                json={"groupKey": "g", "alerts": [], "version": "4"},
            )

        assert (await post("viewer")).status_code == 403
        assert (await post("wrong")).status_code == 401
        assert (await post("responder")).json()["created"] == []

    with_client(scenario)
