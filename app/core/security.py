from datetime import UTC, datetime, timedelta
from typing import Any

import bcrypt
from jose import JWTError, jwt

from app.core.config import get_settings


def _safe_compare(a: str, b: str) -> bool:
    """Constant-time compare that never raises on length mismatch."""
    import secrets

    if a is None or b is None:
        return False
    # Pad to equal length so compare_digest never ValueErrors
    if len(a) != len(b):
        # Still do a dummy compare to keep timing roughly flat, then fail
        secrets.compare_digest(a, a)
        return False
    return secrets.compare_digest(a, b)


def create_admin_token() -> str:
    settings = get_settings()
    expire = datetime.now(UTC) + timedelta(minutes=settings.access_token_expire_minutes)
    payload: dict[str, Any] = {
        "sub": "admin",
        "role": "admin",
        "email": settings.admin_email.lower(),
        "typ": "admin",
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def create_device_token(device_id: str) -> str:
    settings = get_settings()
    expire = datetime.now(UTC) + timedelta(days=settings.device_token_expire_days)
    payload: dict[str, Any] = {
        "sub": device_id,
        "role": "device",
        "typ": "device",
        "exp": expire,
    }
    return jwt.encode(payload, settings.secret_key, algorithm=settings.algorithm)


def decode_access_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.secret_key, algorithms=[settings.algorithm])
    except JWTError as exc:
        raise ValueError("Invalid token") from exc


def verify_admin_credentials(email: str, password: str) -> bool:
    settings = get_settings()
    email_ok = _safe_compare(email.strip().lower(), settings.admin_email.strip().lower())
    stored = settings.admin_password
    if stored.startswith(("$2a$", "$2b$", "$2y$")):
        try:
            password_ok = bcrypt.checkpw(password.encode("utf-8"), stored.encode("utf-8"))
        except (ValueError, TypeError):
            password_ok = False
    else:
        password_ok = _safe_compare(password, stored)
    return email_ok and password_ok


def verify_api_key(provided: str | None) -> bool:
    if not provided:
        return False
    return _safe_compare(provided, get_settings().mobile_api_key)
