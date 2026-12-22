"""Single sign-on with any OpenID Connect provider."""

import logging
import time
from collections.abc import Mapping
from typing import Any

from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth
from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse
from httpx2 import HTTPError
from joserfc.errors import JoseError

from app.auth.roles import Role
from app.config import OidcSettings

logger = logging.getLogger(__name__)


def role_for(settings: OidcSettings, claims: Mapping[str, Any]) -> Role | None:
    """The highest role any of the person's groups gives them."""
    groups = claims.get(settings.groups_claim) or []
    if isinstance(groups, str):
        groups = [groups]
    roles = [
        settings.group_roles[group]
        for group in groups
        if group in settings.group_roles
    ]
    if settings.default_role is not None:
        roles.append(settings.default_role)
    return max(roles, key=list(Role).index, default=None)


def build_router(
    settings: OidcSettings, public_url: str, client_options: dict[str, Any]
) -> APIRouter:
    router = APIRouter(prefix="/auth", include_in_schema=False)
    provider = OAuth().register(
        name="oidc",
        client_id=settings.client_id,
        client_secret=settings.client_secret.get_secret_value(),
        server_metadata_url=(
            str(settings.issuer).rstrip("/") + "/.well-known/openid-configuration"
        ),
        client_kwargs={
            "scope": settings.scopes,
            "code_challenge_method": "S256",
            "timeout": 15,
            **client_options,
        },
    )

    @router.get("/login")
    async def login(request: Request):
        try:
            return await provider.authorize_redirect(
                request, f"{public_url}/auth/callback"
            )
        except HTTPError as exc:
            logger.exception("Could not reach the identity provider")
            raise HTTPException(502, "The identity provider is unavailable") from exc

    @router.get("/callback")
    async def callback(request: Request):
        try:
            # Checks state, PKCE, nonce, and the ID token's signature,
            # issuer, audience and expiry.
            token = await provider.authorize_access_token(request)
            claims = dict(token.get("userinfo") or {})
            if settings.groups_claim not in claims:
                # Some providers only list groups here.
                extra = dict(await provider.userinfo(token=token))
                if extra.get("sub") == claims.get("sub"):
                    claims = extra | claims
        except (OAuthError, JoseError, HTTPError, KeyError, ValueError) as exc:
            logger.warning("Sign-in failed: %s", type(exc).__name__)
            raise HTTPException(401, "Sign-in failed. Please try again.") from exc

        if not claims.get("sub"):
            raise HTTPException(401, "Sign-in failed. Please try again.")
        role = role_for(settings, claims)
        if role is None:
            raise HTTPException(
                403, "Your account isn't in a group that can use IncidentPilot."
            )

        request.session.clear()
        request.session["user"] = {
            "name": claims.get("email")
            or claims.get("preferred_username")
            or claims["sub"],
            "role": role,
            "expires": time.time() + settings.session_hours * 3600,
        }
        return RedirectResponse(f"{public_url}/", status_code=303)

    return router
