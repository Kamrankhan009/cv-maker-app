from uuid import uuid4

from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field

from app.api.deps import require_api_key
from app.core.security import create_device_token

router = APIRouter(prefix="/devices", tags=["devices"])


class DeviceRegisterOut(BaseModel):
    device_id: str
    device_token: str
    token_type: str = "device"


class DeviceRegisterIn(BaseModel):
    """Optional client-suggested id; server validates or issues a new one."""

    device_id: str | None = Field(default=None, min_length=8, max_length=128)


@router.post("/register", response_model=DeviceRegisterOut)
async def register_device(
    payload: DeviceRegisterIn | None = None,
    _api_key: str = Depends(require_api_key),
) -> DeviceRegisterOut:
    """
    Issue a signed device token. Prefer sending X-Device-Token on subsequent calls
    instead of a raw spoofable X-Device-Id.
    """
    suggested = (payload.device_id if payload else None) or None
    if suggested and all(c.isalnum() or c in "._:-" for c in suggested):
        device_id = suggested
    else:
        device_id = f"dev-{uuid4().hex}"
    return DeviceRegisterOut(device_id=device_id, device_token=create_device_token(device_id))
