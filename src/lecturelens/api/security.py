"""
Security module for LectureLens Core Backend.
Optional X-API-Key authentication using timing-attack resistant comparison.
"""
import secrets
from fastapi import Header, HTTPException, status

from lecturelens.config import get_settings


async def verify_api_key(
    x_api_key: str | None = Header(
        None,
        alias="X-API-Key",
        description="Optional API key for protecting public endpoints",
    )
) -> str | None:
    """
    Validates X-API-Key when settings.API_KEY is non-empty.
    Skips enforcement when settings.API_KEY is empty (local dev mode).
    """
    settings = get_settings()
    expected_key = (settings.API_KEY or "").strip()

    if expected_key == "":
        return None

    if not x_api_key or not secrets.compare_digest(x_api_key, expected_key):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-API-Key.",
        )

    return x_api_key
