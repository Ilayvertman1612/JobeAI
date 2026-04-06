"""
API key authentication for JobeAI REST API.

All protected routes declare `api_key: str = Depends(get_api_key)`.
The health endpoint is exempt — it uses no dependency.

Auth flow
---------
  Client sends:  Authorization: Bearer <key>
  Server checks: key == settings.api_key_dev
  On mismatch:   HTTP 401 with WWW-Authenticate: Bearer
  On missing:    HTTP 403 (FastAPI HTTPBearer default)
"""

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

_bearer_scheme = HTTPBearer(
    scheme_name="BearerToken",
    description="API key — include as `Authorization: Bearer <key>`",
    auto_error=True,   # 403 when Authorization header is absent
)


async def get_api_key(
    credentials: HTTPAuthorizationCredentials = Depends(_bearer_scheme),
) -> str:
    """
    FastAPI dependency that validates the Bearer API key.

    Raises 401 if the key doesn't match the configured dev key.
    Raises 403 (auto) if the Authorization header is absent entirely.
    """
    from jobeai.config.settings import get_settings
    expected = get_settings().api_key_dev
    if credentials.credentials != expected:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return credentials.credentials
