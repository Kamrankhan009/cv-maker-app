import re

from fastapi import Depends, Header, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.config import get_settings
from app.core.rate_limit import rate_limit_api
from app.core.security import decode_access_token, verify_api_key

bearer_scheme = HTTPBearer(auto_error=False)

_DEVICE_ID_RE = re.compile(r"^[A-Za-z0-9._:-]{8,128}$")


async def require_admin(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
) -> dict:
    """Admin dashboard only — JWT from POST /api/v1/admin/login."""
    if credentials is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid token") from exc
    if payload.get("role") != "admin" or payload.get("sub") != "admin" or payload.get("typ") != "admin":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Admin access required")
    return payload


async def require_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> str:
    """Mobile APIs — static key from .env (no user login)."""
    if not verify_api_key(x_api_key):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or missing API key")
    rate_limit_api(request, identity="api-key")
    return x_api_key or ""


async def require_device_id(
    x_device_id: str | None = Header(default=None, alias="X-Device-Id"),
    x_device_token: str | None = Header(default=None, alias="X-Device-Token"),
) -> str:
    """
    Resolve device scope.

    Preferred: X-Device-Token (JWT from POST /api/v1/devices/register).
    Legacy: X-Device-Id when ALLOW_LEGACY_DEVICE_ID=true (development).
    """
    settings = get_settings()

    if x_device_token:
        try:
            payload = decode_access_token(x_device_token)
        except ValueError as exc:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid device token"
            ) from exc
        if payload.get("typ") != "device" or payload.get("role") != "device":
            raise HTTPException(status_code=401, detail="Invalid device token")
        device_id = str(payload.get("sub") or "").strip()
        if not device_id or not _DEVICE_ID_RE.match(device_id):
            raise HTTPException(status_code=401, detail="Invalid device token subject")
        return device_id

    if settings.require_device_token or (
        settings.is_production and not settings.allow_legacy_device_id
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="X-Device-Token required. Call POST /api/v1/devices/register first.",
        )

    if not settings.allow_legacy_device_id:
        raise HTTPException(status_code=401, detail="X-Device-Token required")

    if not x_device_id or not x_device_id.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="X-Device-Id header is required (or send X-Device-Token)",
        )
    value = x_device_id.strip()
    if not _DEVICE_ID_RE.match(value):
        raise HTTPException(
            status_code=400,
            detail="X-Device-Id must be 8–128 chars: letters, digits, . _ : -",
        )
    return value
