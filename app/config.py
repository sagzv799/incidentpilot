"""Application settings.

Values come from environment variables, then `.env`, then the optional YAML file
named by `INCIDENTPILOT_CONFIG`, then the defaults below. Keep secrets in the
environment and shareable choices in YAML.
"""

import hashlib
import os
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, HttpUrl, SecretStr, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

from app.auth.roles import Role

PLACEHOLDER_API_KEY = "change_me_to_a_long_random_string"


class ConfigurationError(RuntimeError):
    """The configuration is missing or invalid."""


class RemediationAction(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=r"^[a-z][a-z0-9_]{1,63}$")
    description: str = Field(min_length=1, max_length=500)


DEFAULT_ACTIONS = [
    RemediationAction(
        name="investigate_database_pool",
        description="Check database connection pool usage and limits.",
    ),
    RemediationAction(
        name="review_recent_deployments",
        description="Compare the start of the incident with recent releases.",
    ),
    RemediationAction(
        name="restart_service",
        description="Restart the service. Disruptive, so it needs strong evidence.",
    ),
    RemediationAction(
        name="no_action",
        description="Take no action, because the evidence doesn't support one.",
    ),
]


class InvestigationSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_rounds: int = Field(default=2, ge=1, le=10)


class BackendSettings(BaseModel):
    """Connection to one telemetry backend."""

    model_config = ConfigDict(extra="forbid")

    url: HttpUrl
    token: SecretStr | None = None
    headers: dict[str, str] = Field(default_factory=dict)


# These expect a `service` label. Change them to match your metric names.
DEFAULT_QUERIES = {
    "requests_per_second": (
        'sum(rate(http_requests_total{service="$service"}[5m]))'
    ),
    "error_rate_percent": (
        '100 * sum(rate(http_requests_total{service="$service",status=~"5.."}[5m]))'
        ' / sum(rate(http_requests_total{service="$service"}[5m]))'
    ),
    "latency_p95_seconds": (
        "histogram_quantile(0.95, sum by (le) "
        '(rate(http_request_duration_seconds_bucket{service="$service"}[5m])))'
    ),
}


class PrometheusSettings(BackendSettings):
    service_label: str = Field(default="service", pattern=r"^[a-zA-Z_]\w*$")
    queries: dict[str, str] = Field(
        default_factory=lambda: dict(DEFAULT_QUERIES), min_length=1
    )


class LokiSettings(BackendSettings):
    query: str = (
        '{service="$service"} |~ "(?i)(error|warn|exception|fatal|panic|timeout)"'
    )
    max_lines: int = Field(default=100, ge=1, le=1000)
    redact_patterns: list[str] = Field(default_factory=list)

    @field_validator("redact_patterns")
    @classmethod
    def valid_patterns(cls, patterns: list[str]) -> list[str]:
        for pattern in patterns:
            try:
                re.compile(pattern)
            except re.error as exc:
                raise ValueError(f"invalid pattern {pattern!r}: {exc}") from exc
        return patterns


class TelemetrySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prometheus: PrometheusSettings | None = None
    loki: LokiSettings | None = None
    services: list[str] = Field(default_factory=list)
    lookback_minutes: int = Field(default=60, ge=5, le=1440)
    timeout_seconds: float = Field(default=15, gt=0, le=120)

    @property
    def is_demo(self) -> bool:
        return self.prometheus is None and self.loki is None


class WorkerSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concurrency: int = Field(default=4, ge=1, le=100)
    max_attempts: int = Field(default=3, ge=1, le=20)
    poll_seconds: float = Field(default=1, gt=0, le=60)
    retry_seconds: float = Field(default=30, ge=0, le=3600)
    lease_seconds: float = Field(default=60, ge=1, le=3600)


class AlertSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # The alert label that holds the service name.
    service_label: str = Field(default="service", min_length=1)
    # Limits model costs if many alerts fire at once.
    max_per_hour: int = Field(default=30, ge=1, le=10_000)
    # Investigate an alert again if it is still firing after this long.
    reopen_after_hours: float = Field(default=24, gt=0, le=720)


class ApiKey(BaseModel):
    """A key for automation. Only its hash is stored."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=100)
    role: Role
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class OidcSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    issuer: HttpUrl
    client_id: str = Field(min_length=1)
    client_secret: SecretStr
    # Signs the session cookie. Every copy of the app needs the same value.
    session_secret: SecretStr = Field(min_length=32)
    session_hours: float = Field(default=8, gt=0, le=168)
    scopes: str = "openid email profile"
    groups_claim: str = "groups"
    group_roles: dict[str, Role] = Field(default_factory=dict)
    # The role for people in none of these groups. Empty means no access.
    default_role: Role | None = None


class AuthSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    oidc: OidcSettings | None = None
    api_keys: list[ApiKey] = Field(default_factory=list)


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_nested_delimiter="__",
        env_ignore_empty=True,
        extra="ignore",
    )

    # Model provider: OpenAI or any server with an OpenAI-compatible API.
    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-4.1-mini"
    openai_base_url: str | None = None
    openai_temperature: float | None = 0
    openai_timeout_seconds: float = Field(default=60, gt=0)
    openai_max_retries: int = Field(default=2, ge=0, le=10)
    openai_structured_output: Literal[
        "json_schema", "function_calling", "json_mode"
    ] = "json_schema"

    database_url: SecretStr | None = None
    # A single admin key, for trying the app or a small team.
    api_key: SecretStr | None = None
    # The address people open in their browser.
    public_url: HttpUrl = HttpUrl("http://localhost:5173")
    auth: AuthSettings = Field(default_factory=AuthSettings)

    investigation: InvestigationSettings = Field(
        default_factory=InvestigationSettings
    )
    alerts: AlertSettings = Field(default_factory=AlertSettings)
    worker: WorkerSettings = Field(default_factory=WorkerSettings)
    telemetry: TelemetrySettings = Field(default_factory=TelemetrySettings)
    remediation_actions: list[RemediationAction] = Field(
        default_factory=lambda: list(DEFAULT_ACTIONS), min_length=1
    )

    @field_validator("remediation_actions")
    @classmethod
    def unique_action_names(
        cls, actions: list[RemediationAction]
    ) -> list[RemediationAction]:
        names = [action.name for action in actions]
        if len(names) != len(set(names)):
            raise ValueError("remediation action names must be unique")
        return actions

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        sources = (init_settings, env_settings, dotenv_settings)
        path = os.getenv("INCIDENTPILOT_CONFIG")
        if not path:
            return sources
        return (*sources, _yaml_source(settings_cls, path))

    def require_database_url(self) -> str:
        if self.database_url is None:
            raise ConfigurationError("DATABASE_URL is not set.")
        return self.database_url.get_secret_value()

    def all_api_keys(self) -> list[ApiKey]:
        keys = list(self.auth.api_keys)
        if self.api_key is not None:
            digest = hashlib.sha256(self.api_key.get_secret_value().encode())
            keys.append(
                ApiKey(name="API_KEY", role=Role.ADMIN, sha256=digest.hexdigest())
            )
        return keys

    def check_auth(self) -> None:
        """Refuse to start without a safe way to sign in."""
        key = self.api_key.get_secret_value() if self.api_key else None
        if key == PLACEHOLDER_API_KEY:
            raise ConfigurationError(
                "API_KEY is still the example value. "
                "Generate one with: openssl rand -hex 32"
            )
        if self.auth.oidc is None and not self.all_api_keys():
            raise ConfigurationError(
                "Set API_KEY, auth.api_keys or auth.oidc so people can sign in. "
                "Generate a key with: openssl rand -hex 32"
            )


def _yaml_source(
    settings_cls: type[BaseSettings], path: str
) -> YamlConfigSettingsSource:
    if not Path(path).is_file():
        raise ConfigurationError(f"INCIDENTPILOT_CONFIG file not found: {path}")
    source = YamlConfigSettingsSource(settings_cls, yaml_file=path)
    # A misspelled key would otherwise be ignored without a word.
    values: dict[str, Any] = source()
    unknown = sorted(set(values) - set(settings_cls.model_fields))
    if unknown:
        raise ConfigurationError(f"Unknown keys in {path}: {', '.join(unknown)}")
    return source


@lru_cache
def get_settings() -> Settings:
    # Libraries such as LangSmith read their own variables from the environment.
    load_dotenv(".env")
    return Settings()
