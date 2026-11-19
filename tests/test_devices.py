import pytest
from httpx import AsyncClient

from app.core.config import get_settings


@pytest.mark.asyncio
async def test_device_register_and_token_auth(
    client: AsyncClient, resume_payload: dict
):
    settings = get_settings()
    reg = await client.post(
        "/api/v1/devices/register",
        headers={"X-API-Key": settings.mobile_api_key},
        json={},
    )
    assert reg.status_code == 200, reg.text
    device_id = reg.json()["device_id"]
    token = reg.json()["device_token"]

    headers = {
        "X-API-Key": settings.mobile_api_key,
        "X-Device-Token": token,
    }
    created = await client.post("/api/v1/resumes", json=resume_payload, headers=headers)
    assert created.status_code == 201, created.text
    assert created.json()["device_id"] == device_id

    listed = await client.get("/api/v1/resumes", headers=headers)
    assert listed.status_code == 200
    assert listed.json()["total"] >= 1
