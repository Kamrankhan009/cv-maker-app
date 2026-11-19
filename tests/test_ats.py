import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_ats_score_with_content(client: AsyncClient, mobile_headers: dict[str, str], resume_payload: dict):
    res = await client.post(
        "/api/v1/ats/score",
        headers=mobile_headers,
        json={
            "content": resume_payload["content"],
            "job_description": "Looking for Python FastAPI PostgreSQL engineer",
        },
    )
    assert res.status_code == 200, res.text
    assert 0 <= res.json()["score"] <= 100


@pytest.mark.asyncio
async def test_ats_gap(client: AsyncClient, mobile_headers: dict[str, str], resume_payload: dict):
    res = await client.post(
        "/api/v1/ats/gap",
        headers=mobile_headers,
        json={
            "content": resume_payload["content"],
            "job_description": "Python FastAPI Kubernetes Terraform Docker PostgreSQL",
        },
    )
    assert res.status_code == 200, res.text
    assert isinstance(res.json()["missing_keywords"], list)


@pytest.mark.asyncio
async def test_ats_requires_api_key(client: AsyncClient):
    res = await client.post("/api/v1/ats/score", json={"content": {}})
    assert res.status_code == 401
