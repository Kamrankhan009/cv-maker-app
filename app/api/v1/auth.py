import logging

from fastapi import APIRouter, Depends, HTTPException, Request

from app.api.deps import require_admin
from app.core.config import get_settings
from app.core.rate_limit import rate_limit_login
from app.core.security import create_admin_token, verify_admin_credentials
from app.schemas.auth import AdminLogin, AdminOut, Token

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/admin", tags=["admin"])
settings = get_settings()


@router.post("/login", response_model=Token)
async def admin_login(payload: AdminLogin, request: Request) -> Token:
    """Static admin credentials from .env — no registration."""
    rate_limit_login(request)
    if not verify_admin_credentials(payload.email, payload.password):
        logger.warning("admin_login_failed email=%s", payload.email)
        raise HTTPException(status_code=401, detail="Invalid admin email or password")
    logger.info("admin_login_ok email=%s", payload.email)
    return Token(access_token=create_admin_token())


@router.get("/me", response_model=AdminOut)
async def admin_me(_admin: dict = Depends(require_admin)) -> AdminOut:
    return AdminOut(email=settings.admin_email, role="admin")
