"""Turns Alertmanager notifications into incidents."""

import hashlib
import logging
from collections import defaultdict
from typing import Literal

from pydantic import BaseModel, Field

from app.auth.roles import Principal
from app.config import AlertSettings
from app.services.incidents import IncidentService
from app.telemetry.base import SERVICE_NAME

logger = logging.getLogger(__name__)

MAX_DESCRIPTION = 5000


class Alert(BaseModel):
    status: Literal["firing", "resolved"]
    labels: dict[str, str] = Field(default_factory=dict)
    annotations: dict[str, str] = Field(default_factory=dict)
    startsAt: str = ""


class AlertmanagerPayload(BaseModel):
    """The parts of a version 4 webhook that IncidentPilot uses."""

    groupKey: str
    alerts: list[Alert]


class AlertResult(BaseModel):
    created: list[str] = Field(default_factory=list)
    already_open: int = 0
    resolved: int = 0
    skipped: int = 0


def describe(alerts: list[Alert]) -> str:
    lines = [f"{len(alerts)} alert(s) firing:"]
    for alert in alerts:
        text = (
            alert.annotations.get("description")
            or alert.annotations.get("summary")
            or ""
        )
        severity = alert.labels.get("severity", "unknown")
        lines.append(
            f"- {alert.labels.get('alertname', 'unnamed')} "
            f"(severity {severity}, since {alert.startsAt}) {text}".rstrip()
        )
    return "\n".join(lines)[:MAX_DESCRIPTION]


async def handle_alerts(
    payload: AlertmanagerPayload,
    service: IncidentService,
    settings: AlertSettings,
    actor: Principal,
) -> AlertResult:
    result = AlertResult()
    by_service: dict[str, list[Alert]] = defaultdict(list)
    for alert in payload.alerts:
        name = alert.labels.get(settings.service_label, "")
        if SERVICE_NAME.fullmatch(name):
            by_service[name].append(alert)
        else:
            result.skipped += 1
            logger.warning(
                "Skipped alert %r: no valid %r label",
                alert.labels.get("alertname"), settings.service_label,
            )

    for name, alerts in by_service.items():
        key = hashlib.sha256(f"{payload.groupKey}\0{name}".encode()).hexdigest()
        firing = [alert for alert in alerts if alert.status == "firing"]
        if not firing:
            # If it fires again, that's a new incident.
            result.resolved += await service.close_alert(key)
            continue

        # Alertmanager repeats alerts that are still firing.
        if await service.alert_is_open(key, settings.reopen_after_hours):
            result.already_open += 1
        elif await service.count_recent_alerts() >= settings.max_per_hour:
            result.skipped += len(firing)
            logger.warning("Skipped alert for %s: hourly limit reached", name)
        else:
            incident_id = await service.create_from_alert(
                name, describe(firing), actor, key
            )
            if incident_id is None:
                result.already_open += 1
            else:
                result.created.append(incident_id)
    return result
