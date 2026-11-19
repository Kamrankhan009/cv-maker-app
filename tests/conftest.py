"""
Test fixtures — admin JWT + mobile API key / device id.
"""

from __future__ import annotations

from collections.abc import AsyncGenerator, Generator
from typing import Any
from uuid import uuid4

import cv2
import numpy as np
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.pool import NullPool

import app.models  # noqa: F401
from app.core import minio_client
from app.core.config import get_settings
from app.core.db import Base, get_db
from app.main import app as fastapi_app

settings = get_settings()
get_settings.cache_clear()
settings = get_settings()


def _test_database_url() -> str:
    from urllib.parse import quote_plus

    password = quote_plus(settings.db_password)
    user = quote_plus(settings.db_user)
    db_name = "cvmaker_test" if settings.db_name == "cvmaker" else f"{settings.db_name}_test"
    return (
        f"postgresql+asyncpg://{user}:{password}"
        f"@{settings.db_host}:{settings.db_port}/{db_name}"
    )


TEST_DATABASE_URL = _test_database_url()


class FakeMinioStore:
    def __init__(self) -> None:
        self.objects: dict[str, tuple[bytes, str]] = {}

    def clear(self) -> None:
        self.objects.clear()


fake_store = FakeMinioStore()
_tables_ready = False


def _ensure_test_database_sync() -> str:
    import asyncio

    url = TEST_DATABASE_URL
    if not url.rstrip("/").endswith("_test") and "/cvmaker_test" not in url:
        return url

    async def _create() -> str:
        for candidate in (
            url.rsplit("/", 1)[0] + "/postgres",
            url.rsplit("/", 1)[0] + "/cvmaker",
        ):
            eng = create_async_engine(candidate, isolation_level="AUTOCOMMIT", poolclass=NullPool)
            try:
                async with eng.connect() as conn:
                    exists = await conn.execute(
                        text("SELECT 1 FROM pg_database WHERE datname = 'cvmaker_test'")
                    )
                    if not exists.scalar():
                        await conn.execute(text("CREATE DATABASE cvmaker_test"))
                await eng.dispose()
                return url
            except Exception:
                await eng.dispose()
                continue
        return settings.database_url

    return asyncio.run(_create())


def _install_fake_minio(monkeypatch: pytest.MonkeyPatch) -> FakeMinioStore:
    store = fake_store
    store.clear()

    def upload_bytes(object_key: str, data: bytes, content_type: str) -> str:
        store.objects[object_key] = (data, content_type)
        return object_key

    def download_bytes(object_key: str) -> bytes:
        if object_key not in store.objects:
            raise FileNotFoundError(object_key)
        return store.objects[object_key][0]

    def delete_object(object_key: str) -> None:
        store.objects.pop(object_key, None)

    def presigned_get_url(object_key: str | None) -> str | None:
        if not object_key:
            return None
        return f"http://fake-minio/{object_key}"

    def ensure_bucket() -> None:
        return None

    monkeypatch.setattr(minio_client, "upload_bytes", upload_bytes)
    monkeypatch.setattr(minio_client, "download_bytes", download_bytes)
    monkeypatch.setattr(minio_client, "delete_object", delete_object)
    monkeypatch.setattr(minio_client, "presigned_get_url", presigned_get_url)
    monkeypatch.setattr(minio_client, "ensure_bucket", ensure_bucket)
    return store


@pytest.fixture
def sample_png_bytes() -> bytes:
    h, w = 800, 600
    img = np.ones((h, w, 3), dtype=np.uint8) * 255
    img[:, :200] = (90, 40, 20)
    cv2.rectangle(img, (40, 40), (160, 80), (255, 255, 255), -1)
    cv2.rectangle(img, (240, 40), (520, 90), (20, 20, 20), -1)
    cv2.rectangle(img, (240, 160), (480, 200), (30, 30, 30), -1)
    cv2.circle(img, (100, 160), 40, (180, 160, 140), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


@pytest.fixture(scope="session", autouse=True)
def prepare_database() -> Generator[str, None, None]:
    global _tables_ready
    import asyncio

    db_url = _ensure_test_database_sync()

    async def _reset_schema() -> None:
        eng = create_async_engine(db_url, poolclass=NullPool)
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        await eng.dispose()

    try:
        asyncio.run(_reset_schema())
        _tables_ready = True
    except Exception as exc:
        pytest.skip(f"Test database unavailable ({db_url}): {exc}")

    yield db_url

    async def _drop() -> None:
        eng = create_async_engine(db_url, poolclass=NullPool)
        async with eng.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
        await eng.dispose()

    try:
        asyncio.run(_drop())
    except Exception:
        pass
    _tables_ready = False


@pytest_asyncio.fixture
async def engine(prepare_database: str):
    if not _tables_ready:
        pytest.skip("Test database not ready")
    eng = create_async_engine(prepare_database, echo=False, pool_pre_ping=True, poolclass=NullPool)
    yield eng
    await eng.dispose()


@pytest_asyncio.fixture
async def client(engine, monkeypatch: pytest.MonkeyPatch) -> AsyncGenerator[AsyncClient, None]:
    _install_fake_minio(monkeypatch)
    session_factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            try:
                yield session
            finally:
                await session.close()

    fastapi_app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=fastapi_app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
    fastapi_app.dependency_overrides.clear()
    fake_store.clear()


@pytest_asyncio.fixture
async def admin_headers(client: AsyncClient) -> dict[str, str]:
    login = await client.post(
        "/api/v1/admin/login",
        json={"email": settings.admin_email, "password": settings.admin_password},
    )
    assert login.status_code == 200, login.text
    return {"Authorization": f"Bearer {login.json()['access_token']}"}


@pytest.fixture
def mobile_headers() -> dict[str, str]:
    return {
        "X-API-Key": settings.mobile_api_key,
        "X-Device-Id": f"device-{uuid4().hex[:12]}",
    }


@pytest.fixture
def resume_payload() -> dict[str, Any]:
    return {
        "title": "Software Engineer CV",
        "content": {
            "basics": {
                "name": "Jane Doe",
                "label": "Backend Engineer",
                "email": "jane@example.com",
                "phone": "+1 555 0100",
                "summary": "Backend engineer with 5 years building APIs in Python and FastAPI.",
                "location": "Remote",
            },
            "work": [
                {
                    "name": "Acme",
                    "position": "Engineer",
                    "start_date": "2020-01",
                    "end_date": "2024-01",
                    "summary": ["Built FastAPI services", "Improved ATS pipelines"],
                    "keywords": ["Python", "FastAPI"],
                }
            ],
            "education": [
                {
                    "institution": "State University",
                    "area": "Computer Science",
                    "study_type": "BSc",
                }
            ],
            "skills": [
                {"name": "Python"},
                {"name": "FastAPI"},
                {"name": "PostgreSQL"},
                {"name": "Docker"},
            ],
            "projects": [],
            "certificates": [],
            "languages": [{"language": "English", "fluency": "Native"}],
            "custom_sections": [],
        },
    }
