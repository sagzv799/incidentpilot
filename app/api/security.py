import secrets

from fastapi import (
    HTTPException,
    Security,
    status,
)
from fastapi.security import APIKeyHeader

from app.config import get_settings

api_key_header = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
)


async def require_api_key(
    provided_key: str | None = Security(
        api_key_header
    ),
):
    expected_key = get_settings().require_api_key()

    if (
        not provided_key
        or not secrets.compare_digest(
            provided_key,
            expected_key,
        )
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
        )
