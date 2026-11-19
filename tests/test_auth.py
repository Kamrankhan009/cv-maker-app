import pytest
from httpx import AsyncClient

from app.core.config import get_settings

settings = get_settings()


@pytest.mark.asyncio
async def test_admin_login_and_me(client: AsyncClient):
    bad = await client.post(
        "/api/v1/admin/login",
        json={"email": settings.admin_email, "password": "wrong"},
    )
    assert bad.status_code == 401

    login = await client.post(
        "/api/v1/admin/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert login.status_code == 200
    token = login.json()["access_token"]

    me = await client.get("/api/v1/admin/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200
    assert me.json()["role"] == "admin"
    assert me.json()["email"].lower() == settings.admin_email.lower()


@pytest.mark.asyncio
async def test_admin_me_unauthorized(client: AsyncClient):
    assert (await client.get("/api/v1/admin/me")).status_code == 401


@pytest.mark.asyncio
async def test_no_public_user_register(client: AsyncClient):
    res = await client.post(
        "/api/v1/auth/register",
        json={"email": "a@b.com", "password": "Password123!"},
    )
    assert res.status_code == 404
