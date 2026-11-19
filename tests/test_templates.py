from uuid import uuid4

import pytest
from httpx import AsyncClient

from tests.conftest import fake_store


@pytest.mark.asyncio
async def test_mobile_cannot_upload_template(
    client: AsyncClient, sample_png_bytes: bytes, mobile_headers: dict[str, str]
):
    res = await client.post(
        "/api/v1/admin/templates",
        files={"file": ("modern.png", sample_png_bytes, "image/png")},
        data={"name": "Blocked"},
        headers=mobile_headers,
    )
    assert res.status_code == 401


@pytest.mark.asyncio
async def test_upload_template_returns_image_and_json(
    client: AsyncClient, sample_png_bytes: bytes, admin_headers: dict[str, str]
):
    res = await client.post(
        "/api/v1/admin/templates",
        files={"file": ("modern.png", sample_png_bytes, "image/png")},
        data={"name": "Modern Blue", "tags": "ats_safe,modern", "process_inline": "true"},
        headers=admin_headers,
    )
    assert res.status_code == 201, res.text
    body = res.json()
    assert body["status"] in ("ready", "needs_review")
    assert body["template_json"]["schema_version"] == "1.0"
    assert body["source_url"] and body["preview_url"]
    assert any(k.endswith("/source.png") for k in fake_store.objects)


@pytest.mark.asyncio
async def test_mobile_lists_ready_templates(
    client: AsyncClient,
    sample_png_bytes: bytes,
    admin_headers: dict[str, str],
    mobile_headers: dict[str, str],
):
    upload = await client.post(
        "/api/v1/admin/templates",
        files={"file": ("t.png", sample_png_bytes, "image/png")},
        data={"name": "Ready One"},
        headers=admin_headers,
    )
    assert upload.status_code == 201, upload.text
    tid = upload.json()["id"]

    listed = await client.get("/api/v1/templates", headers=mobile_headers)
    assert listed.status_code == 200
    assert any(i["id"] == tid for i in listed.json()["items"])

    got = await client.get(f"/api/v1/templates/{tid}", headers=mobile_headers)
    assert got.status_code == 200

    # Mobile cannot patch
    assert (
        await client.patch(
            f"/api/v1/admin/templates/{tid}",
            headers=mobile_headers,
            json={"name": "Nope"},
        )
    ).status_code == 401

    deleted = await client.delete(f"/api/v1/admin/templates/{tid}", headers=admin_headers)
    assert deleted.status_code == 204


@pytest.mark.asyncio
async def test_upload_rejects_bad_type(client: AsyncClient, admin_headers: dict[str, str]):
    res = await client.post(
        "/api/v1/admin/templates",
        files={"file": ("notes.txt", b"hello", "text/plain")},
        headers=admin_headers,
    )
    assert res.status_code == 400


@pytest.mark.asyncio
async def test_admin_template_not_found(client: AsyncClient, admin_headers: dict[str, str]):
    missing_id = uuid4()
    assert (
        await client.get(f"/api/v1/admin/templates/{missing_id}", headers=admin_headers)
    ).status_code == 404
