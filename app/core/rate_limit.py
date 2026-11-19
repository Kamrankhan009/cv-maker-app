"""Simple in-process sliding-window rate limiter (per worker)."""

from __future__ import annotations

import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import HTTPException, Request, status

from app.core.config import get_settings

_lock = Lock()
_buckets: dict[str, deque[float]] = defaultdict(deque)


def _client_ip(request: Request) -> str:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return "unknown"


def check_rate_limit(key: str, *, limit: int, window_seconds: float = 60.0) -> None:
    now = time.monotonic()
    cutoff = now - window_seconds
    with _lock:
        q = _buckets[key]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Try again later.",
            )
        q.append(now)


def rate_limit_login(request: Request) -> None:
    settings = get_settings()
    check_rate_limit(
        f"login:{_client_ip(request)}",
        limit=settings.rate_limit_login_per_minute,
    )


def rate_limit_api(request: Request, identity: str) -> None:
    settings = get_settings()
    check_rate_limit(
        f"api:{identity}:{_client_ip(request)}",
        limit=settings.rate_limit_api_per_minute,
    )
