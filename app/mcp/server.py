from mcp.server import FastMCP

from app.mcp.data import SERVICES, LOGS

mcp = FastMCP("IncidentPilot Telemetry")

@mcp.tool()
def list_services() -> list[str]:
    """List services available for investigation."""
    return list(SERVICES.keys())

@mcp.tool()
def get_service_metrics(service_name: str) -> dict:
    """Retrieve error rate, latency, CPU and status
       for a named microservice.
    """
    metrics = SERVICES.get(service_name)

    if not metrics:
        return {"error": "Service not found"}

    return {
        "service": service_name,
        **metrics
    }

@mcp.tool()
def get_service_logs(service_name: str) -> dict:
    """Retrieve recent application logs for
    a named microservice.
    """

    if service_name not in LOGS:
        return {"error": "Service not found"}

    return {
        "service": service_name,
        "logs": LOGS[service_name]
    }

if __name__ == "__main__":
    mcp.run(transport="stdio")