"""Application settings.

Values come from environment variables, then `.env`, then the optional YAML file
named by `INCIDENTPILOT_CONFIG`, then the defaults below. Keep secrets in the
environment and shareable choices in YAML.
"""

import os
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from dotenv import load_dotenv
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import (
    BaseSettings,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
    YamlConfigSettingsSource,
)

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
    api_key: SecretStr | None = None

    investigation: InvestigationSettings = Field(
        default_factory=InvestigationSettings
    )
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

    def require_api_key(self) -> str:
        key = self.api_key.get_secret_value() if self.api_key else ""
        if not key or key == PLACEHOLDER_API_KEY:
            raise ConfigurationError(
                "API_KEY is not set. Generate one with: openssl rand -hex 32"
            )
        return key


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
