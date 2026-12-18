"""FastAPI dependencies: the shared runtime and optional API-key authentication."""

from __future__ import annotations

import secrets

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import APIKeyHeader

from amplora.core.runtime import Amplora

_api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def get_amplora(request: Request) -> Amplora:
    amp: Amplora = request.app.state.amplora
    return amp


def require_api_key(request: Request, api_key: str | None = Depends(_api_key_header)) -> None:
    """Enforce ``X-API-Key`` when ``AMPLORA_API_KEY`` is set; open otherwise (local use)."""
    amp: Amplora = request.app.state.amplora
    expected = amp.settings.api_key
    if expected is None:
        return
    if not api_key or not secrets.compare_digest(api_key, expected.get_secret_value()):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="invalid or missing X-API-Key",
            headers={"WWW-Authenticate": "APIKey"},
        )
