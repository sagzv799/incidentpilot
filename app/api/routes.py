import logging

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    status,
)

from app.api.schemas import (
    DecisionRequest,
    IncidentCreate,
    IncidentResponse,
    IncidentStateResponse,
)
from app.api.security import require_api_key
from app.config import get_settings
from app.telemetry.base import TelemetryError
from app.telemetry.factory import build_metrics

logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/api/v1",
    dependencies=[Depends(require_api_key)],
)


def service_from(request: Request):
    return request.app.state.incident_service


@router.get("/services", response_model=list[str])
async def list_services():
    """Services to suggest. Others may still be investigated."""
    telemetry = get_settings().telemetry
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
    background_tasks: BackgroundTasks,
    request: Request,
):
    service = service_from(request)

    incident_id = await service.create_incident(
        service_name=payload.service_name,
        description=payload.description,
    )

    background_tasks.add_task(
        service.run_investigation,
        incident_id,
        payload.service_name,
        payload.description,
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
    background_tasks: BackgroundTasks,
    request: Request,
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

    # Atomically claim the approval transition.
    claimed = await service.claim_status(
        incident_id,
        expected="awaiting_approval",
        new_status="resuming",
    )

    if not claimed:
        raise HTTPException(
            status_code=409,
            detail="Approval already being processed",
        )

    decision = {
        "approved": payload.decision == "approve",
        "reviewer": payload.reviewer,
        "reason": payload.reason,
    }

    background_tasks.add_task(
        service.resume_investigation,
        incident_id,
        decision,
    )

    return {
        "incident_id": incident_id,
        "status": "resuming",
        "message": "Decision accepted for processing",
    }
