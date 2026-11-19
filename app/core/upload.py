"""Safe upload helpers — size-capped reads + magic-byte validation."""

from __future__ import annotations

from fastapi import HTTPException, UploadFile, status

from app.core.config import get_settings

_MAGIC: list[tuple[bytes, str]] = [
    (b"\xff\xd8\xff", "image/jpeg"),
    (b"\x89PNG\r\n\x1a\n", "image/png"),
]


def detect_image_type(data: bytes) -> str | None:
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    for magic, mime in _MAGIC:
        if data.startswith(magic):
            return mime
    return None


async def read_upload_limited(file: UploadFile, max_bytes: int | None = None) -> bytes:
    settings = get_settings()
    limit = max_bytes if max_bytes is not None else settings.max_upload_bytes
    chunks: list[bytes] = []
    total = 0
    while True:
        chunk = await file.read(64 * 1024)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File too large (max {limit} bytes)",
            )
        chunks.append(chunk)
    data = b"".join(chunks)
    if not data:
        raise HTTPException(status_code=400, detail="Empty file")
    return data


def validate_image_bytes(data: bytes, claimed_type: str | None) -> str:
    settings = get_settings()
    detected = detect_image_type(data)
    if detected is None:
        raise HTTPException(status_code=400, detail="File is not a valid JPEG, PNG, or WebP image")
    if detected not in settings.allowed_image_types:
        raise HTTPException(status_code=400, detail=f"Unsupported type: {detected}")
    # If client sent a type, it must match detected (prevents polyglot tricks)
    if claimed_type and claimed_type not in ("application/octet-stream", detected):
        if claimed_type not in settings.allowed_image_types or claimed_type != detected:
            raise HTTPException(
                status_code=400,
                detail=f"Content-Type {claimed_type} does not match file contents ({detected})",
            )
    return detected
