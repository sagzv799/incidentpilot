import pytest
from pydantic import ValidationError

from app.agents.model import build_model
from app.config import PLACEHOLDER_API_KEY, ConfigurationError, Settings
from app.graphs.supervisor_state import proposal_schema


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch):
    for name in (
        "OPENAI_API_KEY", "OPENAI_MODEL", "OPENAI_BASE_URL", "DATABASE_URL",
        "API_KEY", "INCIDENTPILOT_CONFIG", "INVESTIGATION__MAX_ROUNDS",
    ):
        monkeypatch.delenv(name, raising=False)


def load() -> Settings:
    return Settings(_env_file=None)


def use_yaml(tmp_path, monkeypatch, text: str):
    path = tmp_path / "config.yaml"
    path.write_text(text)
    monkeypatch.setenv("INCIDENTPILOT_CONFIG", str(path))


def test_yaml_is_loaded_and_environment_wins(tmp_path, monkeypatch):
    use_yaml(
        tmp_path, monkeypatch,
        "openai_model: from-yaml\ninvestigation:\n  max_rounds: 4\n",
    )
    assert load().openai_model == "from-yaml"
    assert load().investigation.max_rounds == 4

    monkeypatch.setenv("OPENAI_MODEL", "from-env")
    monkeypatch.setenv("INVESTIGATION__MAX_ROUNDS", "3")
    assert load().openai_model == "from-env"
    assert load().investigation.max_rounds == 3


def test_example_config_is_valid(monkeypatch):
    monkeypatch.setenv("INCIDENTPILOT_CONFIG", "config.example.yaml")
    settings = load()
    assert settings.remediation_actions == Settings.model_fields[
        "remediation_actions"
    ].get_default(call_default_factory=True)


def test_mistakes_in_yaml_are_reported(tmp_path, monkeypatch):
    use_yaml(tmp_path, monkeypatch, "opnai_model: typo\n")
    with pytest.raises(ConfigurationError, match="opnai_model"):
        load()

    use_yaml(tmp_path, monkeypatch, "investigation:\n  max_round: 4\n")
    with pytest.raises(ValidationError):
        load()

    monkeypatch.setenv("INCIDENTPILOT_CONFIG", str(tmp_path / "missing.yaml"))
    with pytest.raises(ConfigurationError, match="not found"):
        load()


def test_duplicate_actions_are_rejected(tmp_path, monkeypatch):
    use_yaml(
        tmp_path, monkeypatch,
        "remediation_actions:\n"
        "  - {name: scale_up, description: a}\n"
        "  - {name: scale_up, description: b}\n",
    )
    with pytest.raises(ValidationError, match="unique"):
        load()


def test_placeholder_api_key_is_refused(monkeypatch):
    monkeypatch.setenv("API_KEY", PLACEHOLDER_API_KEY)
    with pytest.raises(ConfigurationError, match="openssl"):
        load().require_api_key()


def test_model_can_use_a_compatible_server_without_a_key(monkeypatch):
    with pytest.raises(ConfigurationError, match="OPENAI_API_KEY"):
        build_model(load())

    monkeypatch.setenv("OPENAI_BASE_URL", "http://localhost:11434/v1")
    assert build_model(load()).openai_api_base == "http://localhost:11434/v1"


def test_only_configured_actions_can_be_proposed():
    settings = Settings(
        _env_file=None,
        remediation_actions=[{"name": "scale_up", "description": "Add capacity"}],
    )
    schema = proposal_schema(settings.remediation_actions)
    proposal = {"justification": "x", "risk": "low", "expected_outcome": "y"}

    assert schema(action="scale_up", **proposal).action == "scale_up"
    with pytest.raises(ValidationError):
        schema(action="restart_service", **proposal)
