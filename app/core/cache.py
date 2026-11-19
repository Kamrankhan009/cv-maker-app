"""Tiny TTL cache for hot read paths (per process)."""

from __future__ import annotations

import time
from threading import Lock
from typing import Any

_lock = Lock()
_store: dict[str, tuple[float, Any]] = {}


def get_cached(key: str) -> Any | None:
    now = time.monotonic()
    with _lock:
        item = _store.get(key)
        if not item:
            return None
        expires, value = item
        if expires < now:
            _store.pop(key, None)
            return None
        return value


def set_cached(key: str, value: Any, ttl_seconds: float = 30.0) -> None:
    with _lock:
        _store[key] = (time.monotonic() + ttl_seconds, value)


def invalidate_prefix(prefix: str) -> None:
    with _lock:
        for key in list(_store):
            if key.startswith(prefix):
                _store.pop(key, None)
