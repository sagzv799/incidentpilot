from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IncidentCreate(BaseModel):
    # The same rule that telemetry queries enforce.
    service_name: str = Field(
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._/-]{0,119}$",
    )
    description: str = Field(
        min_length=5,
        max_length=5000,
    )


class IncidentResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True
    )

    id: str
    service_name: str
    description: str
    status: str
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime


class DecisionRequest(BaseModel):
    decision: Literal["approve", "reject"]
    # Only used with an API key, to say who is behind it. People who sign in
    # are always recorded under their own name.
    reviewer: str | None = Field(default=None, min_length=1, max_length=200)
    reason: str = Field(min_length=1, max_length=5000)


class IncidentStateResponse(BaseModel):
    incident_id: str
    status: str
    values: dict
    next_nodes: list[str]
    pending_approvals: list[dict]


class PrincipalResponse(BaseModel):
    name: str
    role: str
    kind: str


class AuditEntryResponse(BaseModel):
    model_config = ConfigDict(
        from_attributes=True
    )

    id: int
    at: datetime
    actor: str
    actor_kind: str
    action: str
    incident_id: str
    details: dict
