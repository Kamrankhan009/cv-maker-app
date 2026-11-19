from datetime import timedelta
from functools import lru_cache
from io import BytesIO
from threading import Lock
from urllib.parse import urljoin, urlparse

import urllib3
from minio import Minio
from minio.error import S3Error

from app.core.config import get_settings

_bucket_ready = False
_bucket_lock = Lock()


def _normalize_endpoint(endpoint: str, secure: bool, port_override: int | None) -> tuple[str, bool]:
    """
    MinIO SDK wants host[:port] only — no scheme or path.
    Explicit MINIO_SECURE wins over the URL scheme.
    """
    value = (endpoint or "").strip()
    if not value:
        raise ValueError("MINIO_ENDPOINT is empty")

    use_secure = secure

    if "://" in value:
        parsed = urlparse(value)
        if not parsed.hostname:
            raise ValueError(f"Invalid MINIO_ENDPOINT: {endpoint}")
        host = parsed.hostname
        port = parsed.port
        if port_override and not port:
            port = port_override
        if port and port != (443 if use_secure else 80):
            return f"{host}:{port}", use_secure
        return host, use_secure

    host = value.split("/", 1)[0]
    if port_override and ":" not in host:
        return f"{host}:{port_override}", use_secure
    return host, use_secure


@lru_cache
def get_minio() -> Minio:
    settings = get_settings()
    endpoint, secure = _normalize_endpoint(
        settings.minio_endpoint,
        settings.minio_secure,
        settings.minio_port,
    )
    http_client = urllib3.PoolManager(
        timeout=urllib3.Timeout(connect=5.0, read=30.0),
        retries=False,
    )
    return Minio(
        endpoint,
        access_key=settings.minio_access_key,
        secret_key=settings.minio_secret_key,
        secure=secure,
        http_client=http_client,
    )


def ensure_bucket() -> None:
    global _bucket_ready
    if _bucket_ready:
        return
    with _bucket_lock:
        if _bucket_ready:
            return
        settings = get_settings()
        client = get_minio()
        if not client.bucket_exists(settings.minio_bucket):
            client.make_bucket(settings.minio_bucket)
        _bucket_ready = True


def upload_bytes(object_key: str, data: bytes, content_type: str) -> str:
    settings = get_settings()
    client = get_minio()
    ensure_bucket()
    client.put_object(
        settings.minio_bucket,
        object_key,
        BytesIO(data),
        length=len(data),
        content_type=content_type,
    )
    return object_key


def download_bytes(object_key: str) -> bytes:
    settings = get_settings()
    client = get_minio()
    response = client.get_object(settings.minio_bucket, object_key)
    try:
        return response.read()
    finally:
        response.close()
        response.release_conn()


def delete_object(object_key: str) -> None:
    settings = get_settings()
    client = get_minio()
    try:
        client.remove_object(settings.minio_bucket, object_key)
    except S3Error:
        pass


def public_url(object_key: str) -> str:
    settings = get_settings()
    base = settings.minio_public_url.rstrip("/") + "/"
    return urljoin(base, f"{settings.minio_bucket}/{object_key}")


def presigned_get_url(object_key: str | None) -> str | None:
    if not object_key:
        return None
    settings = get_settings()
    try:
        client = get_minio()
        return client.presigned_get_object(
            settings.minio_bucket,
            object_key,
            expires=timedelta(seconds=settings.presign_expire_seconds),
        )
    except Exception:
        if settings.minio_allow_public_fallback and not settings.is_production:
            return public_url(object_key)
        return None
