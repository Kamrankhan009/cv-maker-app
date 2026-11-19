import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from app.api.v1 import api_router
from app.core.config import get_settings
from app.core.db import engine
import app.models  # noqa: F401 — register models for Alembic/metadata

logger = logging.getLogger(__name__)
settings = get_settings()

ADMIN_STATIC_DIR = Path(__file__).resolve().parent / "static" / "admin"


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response: Response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if settings.is_production:
            response.headers.setdefault(
                "Strict-Transport-Security", "max-age=31536000; includeSubDomains"
            )
        return response


@asynccontextmanager
async def lifespan(_: FastAPI):
    logging.basicConfig(level=logging.INFO if settings.debug else logging.WARNING)
    if settings.secret_key in {"change-me", "dev-secret-change-in-production-cvmaker-2024"}:
        logger.warning("SECRET_KEY is weak — set a long random value before production")
    if settings.is_production and settings.debug:
        logger.warning("DEBUG=true in production is unsafe")
    if not (ADMIN_STATIC_DIR / "index.html").exists():
        logger.warning(
            "Admin UI not built. Run: cd admin && npm install && npm run build"
        )
    yield
    await engine.dispose()


_docs = "/docs" if settings.docs_enabled else None
_redoc = "/redoc" if settings.docs_enabled else None
_openapi = "/openapi.json" if settings.docs_enabled else None

app = FastAPI(
    title=settings.app_name,
    version="1.0.0",
    description="CV Maker API — template engine, resumes, ATS, export",
    lifespan=lifespan,
    docs_url=_docs,
    redoc_url=_redoc,
    openapi_url=_openapi,
)

if settings.trusted_host_list:
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.trusted_host_list)

app.add_middleware(SecurityHeadersMiddleware)

cors_origins = settings.cors_origin_list
app.add_middleware(
    CORSMiddleware,
    allow_origins=cors_origins or [],
    allow_credentials=bool(cors_origins),
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-API-Key", "X-Device-Id", "X-Device-Token"],
)

app.include_router(api_router)


@app.get("/health")
async def health():
    """Liveness — process is up."""
    return {"status": "ok", "engine_version": settings.engine_version}


@app.get("/health/ready")
async def health_ready():
    """Readiness — checks DB (and optionally Redis/MinIO)."""
    checks: dict[str, str] = {}
    ok = True

    try:
        from sqlalchemy import text

        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:
        checks["database"] = f"error: {type(exc).__name__}"
        ok = False

    try:
        from redis.asyncio import from_url as redis_from_url

        r = redis_from_url(settings.redis_url, socket_connect_timeout=2)
        await r.ping()
        await r.aclose()
        checks["redis"] = "ok"
    except Exception as exc:
        checks["redis"] = f"error: {type(exc).__name__}"
        # Redis is optional for sync path — warn but don't fail readiness in development
        if settings.is_production:
            ok = False

    try:
        from app.core import minio_client

        minio_client.ensure_bucket()
        checks["minio"] = "ok"
    except Exception as exc:
        checks["minio"] = f"error: {type(exc).__name__}"
        ok = False

    status_code = 200 if ok else 503
    return JSONResponse(
        status_code=status_code,
        content={"status": "ok" if ok else "degraded", "checks": checks},
    )


def _mount_admin_ui() -> None:
    """Serve the Svelte admin SPA from /admin (built into app/static/admin)."""
    index = ADMIN_STATIC_DIR / "index.html"
    if not index.exists():

        @app.get("/admin")
        @app.get("/admin/")
        @app.get("/admin/{full_path:path}")
        async def admin_missing(full_path: str = ""):
            return {
                "detail": "Admin UI not built. From repo root run: cd admin && npm install && npm run build",
            }

        return

    assets_dir = ADMIN_STATIC_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/admin/assets", StaticFiles(directory=assets_dir), name="admin-assets")

    @app.get("/admin")
    @app.get("/admin/")
    async def admin_index():
        return FileResponse(index)

    @app.get("/admin/{full_path:path}")
    async def admin_spa(full_path: str):
        candidate = (ADMIN_STATIC_DIR / full_path).resolve()
        try:
            candidate.relative_to(ADMIN_STATIC_DIR.resolve())
        except ValueError:
            return FileResponse(index)
        if candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(index)


_mount_admin_ui()
