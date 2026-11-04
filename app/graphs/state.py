
from typing import TypedDict


class IncidentState(TypedDict, total=False):
    # Input
    incident_id: str
    service_name: str

    # Triage output
    severity: str
    metrics: dict

    # Parallel investigation outputs
    metrics_analysis: str
    logs_analysis: str

    # Final analysis
    root_cause: str
    status: str
    error: str
