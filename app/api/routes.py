import logging

from fastapi import (
    APIRouter,
    Depends,
    HTTPException,
    Query,
    Request,
    status,
)

from app.api.schemas import (
    AuditEntryResponse,
    DecisionRequest,
    IncidentCreate,
    IncidentResponse,
    IncidentStateResponse,
    PrincipalResponse,
)
from app.auth.dependencies import Approver, Responder, Viewer, require
from app.auth.roles import Role
from app.services.alerts import (
    AlertmanagerPayload,
    AlertResult,
    handle_alerts,
)
from app.telemetry.base import TelemetryError
from app.telemetry.factory import build_metrics

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(require(Role.VIEWER))],
)


def service_from(request: Request):
    return request.app.state.incident_service


@router.get("/services", response_model=list[str])
async def list_services(request: Request):
    """Services to suggest. Others may still be investigated."""
    telemetry = request.app.state.settings.telemetry
    if telemetry.services:
        return telemetry.services
    try:
        services = await build_metrics(telemetry).list_services()
    except TelemetryError as exc:
        # The name can still be typed in.
        logger.warning("Could not list services: %s", exc)
        return []
    return sorted(services)[:500]


@router.post(
    "/incidents",
    response_model=IncidentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def create_incident(
    payload: IncidentCreate,
    request: Request,
    actor: Responder,
):
    service = service_from(request)

    incident_id = await service.create_incident(
        service_name=payload.service_name,
        description=payload.description,
        actor=actor,
    )

    return await service.get_incident(incident_id)


@router.get(
    "/incidents",
    response_model=list[IncidentResponse],
)
async def list_incidents(request: Request):
    return await service_from(request).list_incidents()


@router.get(
    "/incidents/{incident_id}",
    response_model=IncidentResponse,
)
async def get_incident(
    incident_id: str,
    request: Request,
):
    incident = await service_from(request).get_incident(
        incident_id
    )

    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found",
        )

    return incident


@router.get(
    "/incidents/{incident_id}/state",
    response_model=IncidentStateResponse,
)
async def get_incident_state(
    incident_id: str,
    request: Request,
):
    service = service_from(request)

    incident = await service.get_incident(incident_id)

    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found",
        )

    return await service.get_graph_state(incident_id)


@router.post(
    "/incidents/{incident_id}/decision",
    status_code=status.HTTP_202_ACCEPTED,
)
async def submit_decision(
    incident_id: str,
    payload: DecisionRequest,
    request: Request,
    actor: Approver,
):
    service = service_from(request)

    incident = await service.get_incident(incident_id)

    if incident is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found",
        )

    if incident.status != "awaiting_approval":
        raise HTTPException(
            status_code=409,
            detail="Incident is not awaiting approval",
        )

    # Verify there is a real LangGraph interrupt.
    snapshot = await service.graph.aget_state(
        service.config(incident_id)
    )

    has_interrupt = any(
        task.interrupts
        for task in snapshot.tasks
    )

    if not has_interrupt:
        raise HTTPException(
            status_code=409,
            detail="No pending approval interrupt",
        )

    reviewer = actor.name
    if actor.kind == "api_key" and payload.reviewer:
        reviewer = f"{payload.reviewer} (unverified, API key: {actor.name})"

    decision = {
        "approved": payload.decision == "approve",
        "reviewer": reviewer,
        "reason": payload.reason,
    }

    # Only one of two simultaneous decisions succeeds.
    if not await service.submit_decision(
        incident_id, decision, actor
    ):
        raise HTTPException(
            status_code=409,
            detail="Approval already being processed",
        )

    return {
        "incident_id": incident_id,
        "status": "resuming",
        "message": "Decision accepted for processing",
    }


@router.post(
    "/incidents/{incident_id}/retry",
    response_model=IncidentResponse,
    status_code=status.HTTP_202_ACCEPTED,
)
async def retry_incident(
    incident_id: str,
    request: Request,
    actor: Responder,
):
    """Try a failed investigation again from its last checkpoint."""
    service = service_from(request)

    if await service.get_incident(incident_id) is None:
        raise HTTPException(
            status_code=404,
            detail="Incident not found",
        )

    if not await service.retry(incident_id, actor):
        raise HTTPException(
            status_code=409,
            detail="Only failed incidents can be retried",
        )

    return await service.get_incident(incident_id)


@router.get("/me", response_model=PrincipalResponse)
async def who_am_i(
    actor: Viewer,
):
    return PrincipalResponse(
        name=actor.name, role=actor.role, kind=actor.kind
    )


@router.get(
    "/audit",
    response_model=list[AuditEntryResponse],
    dependencies=[Depends(require(Role.ADMIN))],
)
async def list_audit_entries(
    request: Request,
    before: int | None = None,
    limit: int = Query(default=100, ge=1, le=500),
):
    """Newest first. For older entries, pass the last id as `before`."""
    return await service_from(request).list_audit_entries(before, limit)


@router.post("/webhooks/alertmanager", response_model=AlertResult)
async def receive_alerts(
    payload: AlertmanagerPayload,
    request: Request,
    actor: Responder,
):
    """Start an investigation for each service with a firing alert."""
    return await handle_alerts(
        payload,
        service_from(request),
        request.app.state.settings.alerts,
        actor,
    )
