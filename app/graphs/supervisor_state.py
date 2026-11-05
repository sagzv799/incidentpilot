import operator
from typing import Literal, TypedDict, Annotated

from pydantic import BaseModel, Field

Specialty = Literal["metrics", "logs"]

class InvestigationPlan(BaseModel):
    """A validated decision made by the supervisor."""

    tasks: list[Specialty] = Field(
        description=(
            "Specialists to execute next. "
            "Use an empty list when no more investigation "
            "is needed."
        )
    )

    reasoning: str = Field(
        description="Why these tasks are necessary."
    )

class Finding(TypedDict):
    specialty: str
    analysis: str


class SupervisorState(TypedDict, total=False):
    incident_id: str
    service_name: str

    # Results accumulate across parallel branches
    findings: Annotated[
        list[Finding],
        operator.add
    ]

    # Supervisor decisions
    tasks: list[Specialty]
    reasoning: str
    rounds: int

    # Final output
    report: str
    status: str

    remediation: dict
    approval: dict

class WorkerState(TypedDict):
    """Input sent to one specialist invocation."""
    service_name: str
    specialty: Specialty


class RemediationProposal(BaseModel):
    action: Literal[
        "investigate_database_pool",
        "review_recent_deployments",
        "restart_service",
        "no_action",
    ]

    justification: str = Field(
        description="Evidence supporting this action"
    )

    risk: Literal["low", "medium", "high"]

    expected_outcome: str = Field(
        description="What this action should accomplish"
    )


class ApprovalDecision(BaseModel):
    approved: bool
    reviewer: str = Field(min_length=1)
    reason: str = Field(min_length=1)
