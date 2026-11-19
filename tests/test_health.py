import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_health(client: AsyncClient):
    res = await client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert "engine_version" in body


@pytest.mark.asyncio
async def test_openapi_docs(client: AsyncClient):
    res = await client.get("/openapi.json")
    assert res.status_code == 200
    paths = res.json()["paths"]
    assert "/api/v1/templates" in paths
    assert "/api/v1/resumes" in paths
    assert "/api/v1/ats/score" in paths
    assert "/api/v1/export/pdf" in paths
    assert "/api/v1/auth/login" in paths
