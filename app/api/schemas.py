from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class IncidentCreate(BaseModel):
    service_name: str = Field(
        min_length=1,
        max_length=120,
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
    reviewer: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class IncidentStateResponse(BaseModel):
    incident_id: str
    status: str
    values: dict
    next_nodes: list[str]
    pending_approvals: list[dict]
