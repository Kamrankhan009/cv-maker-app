import pytest
from httpx import AsyncClient

from tests.conftest import fake_store


@pytest.mark.asyncio
async def test_export_pdf(
    client: AsyncClient,
    mobile_headers: dict[str, str],
    admin_headers: dict[str, str],
    resume_payload: dict,
    sample_png_bytes: bytes,
):
    upload = await client.post(
        "/api/v1/admin/templates",
        files={"file": ("e.png", sample_png_bytes, "image/png")},
        data={"name": "Export Tpl"},
        headers=admin_headers,
    )
    assert upload.status_code == 201, upload.text

    created = await client.post(
        "/api/v1/resumes",
        json={**resume_payload, "template_id": upload.json()["id"]},
        headers=mobile_headers,
    )
    assert created.status_code == 201, created.text

    exported = await client.post(
        "/api/v1/export/pdf",
        headers=mobile_headers,
        json={"resume_id": created.json()["id"]},
    )
    assert exported.status_code == 200, exported.text
    assert exported.json()["format"] == "pdf"
    assert any(k.endswith(".pdf") for k in fake_store.objects)


@pytest.mark.asyncio
async def test_export_requires_api_key(client: AsyncClient):
    from uuid import uuid4

    res = await client.post("/api/v1/export/pdf", json={"resume_id": str(uuid4())})
    assert res.status_code == 401
