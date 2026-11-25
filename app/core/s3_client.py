"""AWS S3 (or S3-compatible) object storage."""

from __future__ import annotations

from functools import lru_cache
from threading import Lock
from urllib.parse import urljoin

import boto3
from botocore.client import Config
from botocore.exceptions import ClientError

from app.core.config import get_settings

_bucket_ready = False
_bucket_lock = Lock()


def _default_aws_endpoint(region: str) -> str:
    # Regional endpoint avoids signature/region mismatches on s3.amazonaws.com
    if not region or region == "us-east-1":
        return "https://s3.us-east-1.amazonaws.com"
    return f"https://s3.{region}.amazonaws.com"


@lru_cache
def get_s3_client():
    settings = get_settings()
    endpoint = (settings.s3_endpoint_url or "").strip() or _default_aws_endpoint(settings.s3_region)
    style = (settings.s3_addressing_style or "virtual").strip()
    if style == "auto":
        style = "virtual"

    return boto3.client(
        "s3",
        aws_access_key_id=settings.s3_access_key,
        aws_secret_access_key=settings.s3_secret_key,
        region_name=settings.s3_region,
        endpoint_url=endpoint,
        config=Config(
            signature_version="s3v4",
            connect_timeout=5,
            read_timeout=30,
            retries={"max_attempts": 2},
            s3={"addressing_style": style},
        ),
    )


def ensure_bucket() -> None:
    global _bucket_ready
    if _bucket_ready:
        return
    with _bucket_lock:
        if _bucket_ready:
            return
        settings = get_settings()
        client = get_s3_client()
        bucket = settings.s3_bucket
        try:
            client.head_bucket(Bucket=bucket)
        except ClientError:
            params: dict = {"Bucket": bucket}
            if settings.s3_region and settings.s3_region != "us-east-1":
                params["CreateBucketConfiguration"] = {
                    "LocationConstraint": settings.s3_region
                }
            try:
                client.create_bucket(**params)
            except ClientError:
                client.head_bucket(Bucket=bucket)
        _ensure_cors(client, bucket)
        _bucket_ready = True


def _ensure_cors(client, bucket: str) -> None:
    """Allow browser <img> / fetch from admin origins to load presigned objects."""
    try:
        client.put_bucket_cors(
            Bucket=bucket,
            CORSConfiguration={
                "CORSRules": [
                    {
                        "AllowedHeaders": ["*"],
                        "AllowedMethods": ["GET", "HEAD"],
                        "AllowedOrigins": ["*"],
                        "ExposeHeaders": ["ETag", "Content-Length", "Content-Type"],
                        "MaxAgeSeconds": 3600,
                    }
                ]
            },
        )
    except ClientError:
        # Missing s3:PutBucketCors — previews may still work for simple <img> GETs
        pass


def upload_bytes(object_key: str, data: bytes, content_type: str) -> str:
    settings = get_settings()
    client = get_s3_client()
    ensure_bucket()
    client.put_object(
        Bucket=settings.s3_bucket,
        Key=object_key,
        Body=data,
        ContentType=content_type,
    )
    return object_key


def download_bytes(object_key: str) -> bytes:
    settings = get_settings()
    client = get_s3_client()
    response = client.get_object(Bucket=settings.s3_bucket, Key=object_key)
    return response["Body"].read()


def delete_object(object_key: str) -> None:
    settings = get_settings()
    client = get_s3_client()
    try:
        client.delete_object(Bucket=settings.s3_bucket, Key=object_key)
    except ClientError:
        pass


def public_url(object_key: str) -> str:
    settings = get_settings()
    base = (settings.s3_public_url or "").rstrip("/")
    if base:
        return urljoin(base + "/", object_key.lstrip("/"))
    return (
        f"https://{settings.s3_bucket}.s3.{settings.s3_region}.amazonaws.com/"
        f"{object_key}"
    )


def presigned_get_url(object_key: str | None) -> str | None:
    if not object_key:
        return None
    settings = get_settings()
    try:
        client = get_s3_client()
        return client.generate_presigned_url(
            "get_object",
            Params={"Bucket": settings.s3_bucket, "Key": object_key},
            ExpiresIn=settings.presign_expire_seconds,
        )
    except Exception:
        if settings.s3_allow_public_fallback and not settings.is_production:
            return public_url(object_key)
        return None


def reset_client_cache() -> None:
    """Call after .env / settings reload in tests."""
    global _bucket_ready
    get_s3_client.cache_clear()
    _bucket_ready = False
