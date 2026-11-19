from uuid import uuid4

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_resume_crud_with_api_key(
    client: AsyncClient,
    mobile_headers: dict[str, str],
    admin_headers: dict[str, str],
    resume_payload: dict,
    sample_png_bytes: bytes,
):
    upload = await client.post(
        "/api/v1/admin/templates",
        files={"file": ("tpl.png", sample_png_bytes, "image/png")},
        data={"name": "Resume Tpl"},
        headers=admin_headers,
    )
    assert upload.status_code == 201, upload.text
    template_id = upload.json()["id"]

    created = await client.post(
        "/api/v1/resumes",
        json={**resume_payload, "template_id": template_id},
        headers=mobile_headers,
    )
    assert created.status_code == 201, created.text
    resume_id = created.json()["id"]
    assert created.json()["device_id"] == mobile_headers["X-Device-Id"]

    listed = await client.get("/api/v1/resumes", headers=mobile_headers)
    assert listed.status_code == 200
    body = listed.json()
    assert "items" in body and "total" in body
    assert any(r["id"] == resume_id for r in body["items"])

    other = {**mobile_headers, "X-Device-Id": "other-device"}
    assert (await client.get(f"/api/v1/resumes/{resume_id}", headers=other)).status_code == 404

    deleted = await client.delete(f"/api/v1/resumes/{resume_id}", headers=mobile_headers)
    assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_resume_requires_api_key(client: AsyncClient, resume_payload: dict):
    res = await client.post("/api/v1/resumes", json=resume_payload)
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_resume_requires_device_id(
    client: AsyncClient, resume_payload: dict, mobile_headers: dict[str, str]
):
    headers = {"X-API-Key": mobile_headers["X-API-Key"]}
    res = await client.post("/api/v1/resumes", json=resume_payload, headers=headers)
    assert res.status_code == 400
