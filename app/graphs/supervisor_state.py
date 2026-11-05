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

class WorkerState(TypedDict):
    """Input sent to one specialist invocation."""
    service_name: str
    specialty: Specialty