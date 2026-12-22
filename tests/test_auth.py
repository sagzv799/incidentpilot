import asyncio
import hashlib
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock
from urllib.parse import parse_qs, urlsplit

import httpx2 as httpx
import pytest
from joserfc import jwt
from joserfc.jwk import RSAKey

from app.api.main import create_app
from app.auth.oidc import role_for
from app.auth.roles import Role
from app.config import ConfigurationError, Settings
from tests.test_api import sample_incident

ISSUER = "https://idp.example.com"
CSRF = {"X-IncidentPilot-Client": "dashboard"}


class IdentityProvider:
    """A small OpenID Connect provider that signs real tokens."""

    def __init__(self, **claims):
        self.key = RSAKey.generate_key(2048, {"kid": "1"})
        self.signing_key = self.key
        self.claims = {"sub": "1", "email": "sam@example.com", **claims}
        self.nonce = ""

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path == "/.well-known/openid-configuration":
            return httpx.Response(200, json={
                "issuer": ISSUER,
                "authorization_endpoint": f"{ISSUER}/authorize",
                "token_endpoint": f"{ISSUER}/token",
                "userinfo_endpoint": f"{ISSUER}/userinfo",
                "jwks_uri": f"{ISSUER}/keys",
                "id_token_signing_alg_values_supported": ["RS256"],
            })
        if path == "/keys":
            return httpx.Response(
                200, json={"keys": [self.key.as_dict(private=False)]}
            )
        if path == "/userinfo":
            return httpx.Response(200, json=self.claims)
        assert path == "/token"
        assert b"code_verifier=" in request.content
        now = int(time.time())
        token = jwt.encode({"alg": "RS256", "kid": "1"}, {
            "iss": ISSUER, "aud": "incidentpilot", "iat": now, "exp": now + 60,
            "nonce": self.nonce, **self.claims,
        }, self.signing_key)
        return httpx.Response(200, json={
            "access_token": "a", "token_type": "Bearer", "id_token": token,
        })


def settings(**extra) -> Settings:
    return Settings(_env_file=None, public_url="https://pilot.example.com", auth={
        "oidc": {
            "issuer": ISSUER,
            "client_id": "incidentpilot",
            "client_secret": "secret",
            "session_secret": "s" * 32,
            "group_roles": {"sre": "approver", "eng": "responder"},
        },
        "api_keys": [
            {
                "name": role, "role": role,
                "sha256": hashlib.sha256(role.encode()).hexdigest(),
            }
            for role in Role
        ],
    }, **extra)


def fake_service():
    return SimpleNamespace(
        create_incident=AsyncMock(return_value="test-123"),
        get_incident=AsyncMock(return_value=sample_incident()),
        list_incidents=AsyncMock(return_value=[]),
        list_audit_entries=AsyncMock(return_value=[]),
        retry=AsyncMock(return_value=True),
        config=lambda incident_id: {},
        submit_decision=AsyncMock(return_value=True),
        graph=SimpleNamespace(aget_state=AsyncMock(
            return_value=SimpleNamespace(tasks=[SimpleNamespace(interrupts=[1])])
        )),
    )


def with_client(scenario, idp=None):
    async def main():
        app = create_app(
            settings(),
            {"transport": httpx.MockTransport(idp or IdentityProvider())},
        )
        app.state.incident_service = service = fake_service()
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="https://pilot.example.com",
        ) as client:
            await scenario(client, service)

    asyncio.run(main())


async def sign_in(client, idp, **changes):
    response = await client.get("/auth/login")
    assert response.status_code == 302
    query = parse_qs(urlsplit(response.headers["location"]).query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["redirect_uri"] == ["https://pilot.example.com/auth/callback"]
    idp.nonce = changes.get("nonce", query["nonce"][0])
    return await client.get("/auth/callback", params={
        "code": "c", "state": changes.get("state", query["state"][0]),
    })


@pytest.mark.parametrize("role", list(Role))
def test_each_role_can_only_do_its_part(role):
    async def scenario(client, service):
        service.get_incident.return_value.status = "awaiting_approval"
        incident = {"service_name": "checkout-api", "description": "errors"}
        decision = {"decision": "approve", "reason": "ok"}
        path = "/api/v1/incidents"
        for method, url, body, needed in [
            ("GET", path, None, Role.VIEWER),
            ("GET", "/api/v1/me", None, Role.VIEWER),
            ("POST", path, incident, Role.RESPONDER),
            ("POST", f"{path}/1/retry", None, Role.RESPONDER),
            ("POST", f"{path}/1/decision", decision, Role.APPROVER),
            ("GET", "/api/v1/audit", None, Role.ADMIN),
        ]:
            response = await client.request(
                method, url, json=body, headers={"X-API-Key": role.value}
            )
            allowed = role.includes(needed)
            assert (response.status_code < 300) == allowed, (url, response.text)
            if not allowed:
                assert response.status_code == 403

    with_client(scenario)


def test_sign_in_records_the_verified_name():
    idp = IdentityProvider(groups=["eng", "sre", "other"])

    async def scenario(client, service):
        assert (await client.get("/api/v1/me")).status_code == 401
        response = await sign_in(client, idp)
        assert response.headers["location"] == "https://pilot.example.com/"
        cookie = response.headers["set-cookie"].lower()
        assert "httponly" in cookie and "secure" in cookie

        me = (await client.get("/api/v1/me")).json()
        assert me == {"name": "sam@example.com", "role": "approver", "kind": "user"}

        service.get_incident.return_value.status = "awaiting_approval"
        body = {"decision": "approve", "reviewer": "someone else", "reason": "ok"}
        url = "/api/v1/incidents/1/decision"
        # A forged request from another website lacks the header.
        assert (await client.post(url, json=body)).status_code == 403
        assert (await client.post(url, json=body, headers=CSRF)).status_code == 202
        decision = service.submit_decision.await_args.args[1]
        assert decision["reviewer"] == "sam@example.com"

        await client.post("/auth/logout")
        assert (await client.get("/api/v1/me")).status_code == 401

    with_client(scenario, idp)


@pytest.mark.parametrize("changes", [{"state": "wrong"}, {"nonce": "wrong"}])
def test_tampered_sign_in_is_refused(changes):
    idp = IdentityProvider(groups=["sre"])

    async def scenario(client, service):
        assert (await sign_in(client, idp, **changes)).status_code == 401
        assert (await client.get("/api/v1/me")).status_code == 401

    with_client(scenario, idp)


@pytest.mark.parametrize("claims", [
    {"iss": "https://evil.example.com"}, {"aud": "another-app"}, {"exp": 1},
])
def test_token_for_someone_else_is_refused(claims):
    idp = IdentityProvider(groups=["sre"], **claims)

    async def scenario(client, service):
        assert (await sign_in(client, idp)).status_code == 401

    with_client(scenario, idp)


def test_token_signed_with_another_key_is_refused():
    idp = IdentityProvider(groups=["sre"])
    idp.signing_key = RSAKey.generate_key(2048, {"kid": "1"})

    async def scenario(client, service):
        assert (await sign_in(client, idp)).status_code == 401

    with_client(scenario, idp)


def test_people_outside_the_groups_are_refused():
    idp = IdentityProvider(groups=["marketing"])

    async def scenario(client, service):
        assert (await sign_in(client, idp)).status_code == 403
        assert (await client.get("/api/v1/me")).status_code == 401

    with_client(scenario, idp)


def test_session_ends(monkeypatch):
    idp = IdentityProvider(groups=["sre"])

    async def scenario(client, service):
        await sign_in(client, idp)
        now = time.time()
        monkeypatch.setattr(
            "app.auth.dependencies.time.time", lambda: now + 9 * 3600
        )
        assert (await client.get("/api/v1/me")).status_code == 401

    with_client(scenario, idp)


def test_api_key_reviewer_is_marked_unverified():
    async def scenario(client, service):
        service.get_incident.return_value.status = "awaiting_approval"
        await client.post(
            "/api/v1/incidents/1/decision", headers={"X-API-Key": "approver"},
            json={"decision": "reject", "reviewer": "Sam", "reason": "no"},
        )
        assert service.submit_decision.await_args.args[1]["reviewer"] == (
            "Sam (unverified, API key: approver)"
        )

    with_client(scenario)


def test_highest_group_wins_and_default_applies():
    oidc = settings().auth.oidc
    assert role_for(oidc, {"groups": ["eng", "sre"]}) is Role.APPROVER
    assert role_for(oidc, {"groups": "eng"}) is Role.RESPONDER
    assert role_for(oidc, {}) is None
    oidc.default_role = Role.VIEWER
    assert role_for(oidc, {}) is Role.VIEWER


def test_app_refuses_to_start_without_a_way_to_sign_in(monkeypatch):
    monkeypatch.delenv("API_KEY", raising=False)
    with pytest.raises(ConfigurationError):
        Settings(_env_file=None).check_auth()
    settings().check_auth()


def test_identity_provider_outage_is_reported():
    def down(request):
        raise httpx.ConnectError("no route to host")

    async def scenario(client, service):
        assert (await client.get("/auth/login")).status_code == 502

    with_client(scenario, down)
