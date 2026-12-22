from langchain_openai import ChatOpenAI
from pydantic import SecretStr

from app.config import ConfigurationError, Settings


def build_model(settings: Settings) -> ChatOpenAI:
    api_key = settings.openai_api_key
    if api_key is None and settings.openai_base_url is None:
        raise ConfigurationError(
            "OPENAI_API_KEY is not set. It is optional only when "
            "OPENAI_BASE_URL points to a server that needs no key."
        )
    return ChatOpenAI(
        model=settings.openai_model,
        # The client insists on a value even when the server ignores it.
        api_key=api_key or SecretStr("not-needed"),
        base_url=settings.openai_base_url,
        temperature=settings.openai_temperature,
        timeout=settings.openai_timeout_seconds,
        max_retries=settings.openai_max_retries,
    )
