import hashlib
import secrets
import time
from collections.abc import Callable, Coroutine
from typing import Annotated, Any

from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader

from app.auth.roles import Principal, Role
from app.config import Settings

CSRF_HEADER = "X-IncidentPilot-Client"

api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def principal_from_key(settings: Settings, provided: str) -> Principal | None:
    digest = hashlib.sha256(provided.encode()).hexdigest()
    found = None
    # Check every key, so timing doesn't reveal which one matched.
    for key in settings.all_api_keys():
        if secrets.compare_digest(digest, key.sha256):
            found = Principal(name=key.name, role=key.role, kind="api_key")
    return found


def principal_from_session(request: Request) -> Principal | None:
    user = request.session.get("user") if "session" in request.scope else None
    if not user or user["expires"] <= time.time():
        return None
    # Another website can't add this header, so it can't act for the user.
    if (
        request.method not in ("GET", "HEAD", "OPTIONS")
        and CSRF_HEADER not in request.headers
    ):
        raise HTTPException(
            status.HTTP_403_FORBIDDEN, f"The {CSRF_HEADER} header is required"
        )
    return Principal(name=user["name"], role=Role(user["role"]), kind="user")


async def current_principal(
    request: Request,
    provided_key: Annotated[str | None, Security(api_key_header)] = None,
) -> Principal:
    # Alertmanager and many other tools can only send a bearer token.
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if not provided_key and scheme.lower() == "bearer":
        provided_key = token.strip()

    if provided_key:
        principal = principal_from_key(request.app.state.settings, provided_key)
        detail = "Invalid API key"
    else:
        principal = principal_from_session(request)
        detail = "Sign in or send an API key"
    if principal is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail)
    return principal


def require(role: Role) -> Callable[..., Coroutine[Any, Any, Principal]]:
    async def check(
        principal: Annotated[Principal, Security(current_principal)],
    ) -> Principal:
        if not principal.role.includes(role):
            raise HTTPException(
                status.HTTP_403_FORBIDDEN, f"This needs the {role} role"
            )
        return principal

    return check


Viewer = Annotated[Principal, Security(require(Role.VIEWER))]
Responder = Annotated[Principal, Security(require(Role.RESPONDER))]
Approver = Annotated[Principal, Security(require(Role.APPROVER))]
