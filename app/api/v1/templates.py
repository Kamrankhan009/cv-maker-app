import logging
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_admin, require_api_key
from app.core.cache import get_cached, set_cached
from app.core.config import get_settings
from app.core.db import get_db
from app.core.upload import read_upload_limited, validate_image_bytes
from app.schemas.template import TemplateListOut, TemplateOut, TemplatePatch
from app.services import template_service

logger = logging.getLogger(__name__)
router = APIRouter(tags=["templates"])
settings = get_settings()

# ── Admin dashboard (JWT) ────────────────────────────────────────────────────
admin_router = APIRouter(prefix="/admin/templates", tags=["admin-templates"])


@admin_router.post("", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
async def upload_template(
    file: UploadFile = File(...),
    name: str | None = Form(None),
    tags: str | None = Form(None, description="Comma-separated tags"),
    process_inline: bool | None = Form(None),
    db: AsyncSession = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> TemplateOut:
    data = await read_upload_limited(file)
    content_type = validate_image_bytes(data, file.content_type)
    tag_list = [t.strip() for t in (tags or "").split(",") if t.strip()][:20]
    logger.info("admin_upload email=%s name=%s bytes=%s", admin.get("email"), name, len(data))
    template = await template_service.create_template_from_upload(
        db,
        file_bytes=data,
        content_type=content_type,
        name=name or (file.filename.rsplit(".", 1)[0] if file.filename else None),
        tags=tag_list,
        user_id=None,
        process_inline=process_inline if process_inline is not None else True,
    )
    return template_service.template_to_out(template)


@admin_router.get("", response_model=TemplateListOut)
async def admin_list_templates(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: str | None = Query(None, alias="status"),
    tag: str | None = None,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_admin),
) -> TemplateListOut:
    items, total = await template_service.list_templates(
        db, page=page, page_size=page_size, status=status_filter, tag=tag
    )
    return TemplateListOut(
        items=[template_service.template_to_summary(t) for t in items],
        total=total,
        page=page,
        page_size=page_size,
    )


@admin_router.get("/{template_id}", response_model=TemplateOut)
async def admin_get_template(
    template_id: UUID,
    db: AsyncSession = Depends(get_db),
    _admin: dict = Depends(require_admin),
) -> TemplateOut:
    template = await template_service.get_template(db, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return template_service.template_to_out(template)


@admin_router.patch("/{template_id}", response_model=TemplateOut)
async def patch_template(
    template_id: UUID,
    payload: TemplatePatch,
    db: AsyncSession = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> TemplateOut:
    template = await template_service.get_template(db, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    logger.info("admin_patch email=%s template_id=%s", admin.get("email"), template_id)
    updated = await template_service.patch_template(db, template, payload)
    return template_service.template_to_out(updated)


@admin_router.post("/{template_id}/reprocess", response_model=TemplateOut)
async def reprocess_template(
    template_id: UUID,
    process_inline: bool = Query(True),
    db: AsyncSession = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> TemplateOut:
    template = await template_service.get_template(db, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    if not template.source_key:
        raise HTTPException(status_code=400, detail="No source image to reprocess")
    logger.info("admin_reprocess email=%s template_id=%s", admin.get("email"), template_id)
    updated = await template_service.reprocess_template(
        db, template, process_inline=process_inline
    )
    return template_service.template_to_out(updated)


@admin_router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_template(
    template_id: UUID,
    db: AsyncSession = Depends(get_db),
    admin: dict = Depends(require_admin),
) -> None:
    template = await template_service.get_template(db, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    logger.info("admin_delete email=%s template_id=%s", admin.get("email"), template_id)
    await template_service.delete_template(db, template)


# ── Mobile (API key) ─────────────────────────────────────────────────────────
mobile_router = APIRouter(prefix="/templates", tags=["templates"])


@mobile_router.get("", response_model=TemplateListOut)
async def list_templates(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    tag: str | None = None,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
) -> TemplateListOut:
    cache_key = f"templates:ready:{page}:{page_size}:{tag or ''}"
    cached = get_cached(cache_key)
    if cached is not None:
        return cached

    items, total = await template_service.list_templates(
        db, page=page, page_size=page_size, status="ready", tag=tag
    )
    out = TemplateListOut(
        items=[template_service.template_to_summary(t) for t in items],
        total=total,
        page=page,
        page_size=page_size,
    )
    set_cached(cache_key, out, ttl_seconds=30.0)
    return out


@mobile_router.get("/{template_id}", response_model=TemplateOut)
async def get_template(
    template_id: UUID,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
) -> TemplateOut:
    template = await template_service.get_template(db, template_id)
    if not template or template.status != "ready":
        raise HTTPException(status_code=404, detail="Template not found")
    return template_service.template_to_out(template)


@mobile_router.get("/{template_id}/json")
async def get_template_json(
    template_id: UUID,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
):
    template = await template_service.get_template(db, template_id)
    if not template or template.status != "ready":
        raise HTTPException(status_code=404, detail="Template not found")
    if not template.json_data:
        raise HTTPException(status_code=409, detail="Template JSON not ready")
    return template.json_data
