import json
import logging
import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import s3_client
from app.core.async_io import run_sync
from app.core.cache import invalidate_prefix
from app.core.config import get_settings
from app.core.jobs import enqueue_template_extraction
from app.engine.pipeline import process_template_image
from app.models.job import Job
from app.models.template import Template, TemplateVersion
from app.schemas.template import (
    TemplateCategoryGroup,
    TemplateGroupedOut,
    TemplateOut,
    TemplatePatch,
    TemplateStatus,
    TemplateSummaryOut,
)

logger = logging.getLogger(__name__)
settings = get_settings()

UNCATEGORIZED = "uncategorized"


def normalize_category(value: str | None) -> str | None:
    """Trim and collapse whitespace; empty → None."""
    if value is None:
        return None
    cleaned = " ".join(value.strip().split())
    if not cleaned:
        return None
    return cleaned[:100]


def _ext_for_content_type(content_type: str) -> str:
    return {
        "image/jpeg": "jpg",
        "image/png": "png",
        "image/webp": "webp",
    }.get(content_type, "bin")


def _safe_error(exc: Exception) -> str:
    msg = str(exc)
    return msg[:300] + "…" if len(msg) > 300 else msg


def template_to_summary(template: Template) -> TemplateSummaryOut:
    return TemplateSummaryOut(
        id=template.id,
        name=template.name,
        status=TemplateStatus(template.status),
        schema_version=template.schema_version,
        engine_version=template.engine_version,
        confidence=template.confidence,
        tags=list(template.tags or []),
        category=template.category,
        preview_url=s3_client.presigned_get_url(template.preview_key),
        created_at=template.created_at,
        updated_at=template.updated_at,
    )


def template_to_out(template: Template) -> TemplateOut:
    return TemplateOut(
        id=template.id,
        name=template.name,
        status=TemplateStatus(template.status),
        schema_version=template.schema_version,
        engine_version=template.engine_version,
        confidence=template.confidence,
        tags=list(template.tags or []),
        category=template.category,
        template_json=template.json_data,
        source_url=s3_client.presigned_get_url(template.source_key),
        preview_url=s3_client.presigned_get_url(template.preview_key),
        error_message=template.error_message,
        created_at=template.created_at,
        updated_at=template.updated_at,
    )


async def create_template_from_upload(
    db: AsyncSession,
    *,
    file_bytes: bytes,
    content_type: str,
    name: str | None,
    tags: list[str],
    user_id: uuid.UUID | None,
    category: str | None = None,
    process_inline: bool | None = None,
) -> Template:
    if process_inline is None:
        process_inline = settings.process_inline_default

    template_id = uuid.uuid4()
    ext = _ext_for_content_type(content_type)
    source_key = f"templates/{template_id}/source.{ext}"
    await run_sync(s3_client.upload_bytes, source_key, file_bytes, content_type)

    template = Template(
        id=template_id,
        name=name or "Untitled Template",
        status=TemplateStatus.processing.value,
        source_key=source_key,
        tags=tags or [],
        category=normalize_category(category),
        created_by=user_id,
        schema_version="1.0",
        engine_version=settings.engine_version,
    )
    db.add(template)

    job = Job(
        type="template_extract",
        status="pending",
        input_ref=str(template_id),
    )
    db.add(job)
    await db.commit()
    await db.refresh(template)

    if process_inline:
        await run_template_extraction(db, template_id)
        await db.refresh(template)
    else:
        await enqueue_template_extraction(template_id)

    invalidate_prefix("templates:")
    return template


async def run_template_extraction(db: AsyncSession, template_id: uuid.UUID) -> Template:
    result = await db.execute(select(Template).where(Template.id == template_id))
    template = result.scalar_one()
    template.status = TemplateStatus.processing.value
    await db.commit()

    job_result = await db.execute(
        select(Job)
        .where(Job.input_ref == str(template_id), Job.type == "template_extract")
        .order_by(Job.created_at.desc())
    )
    job = job_result.scalars().first()
    if job:
        job.status = "running"
        await db.commit()

    try:
        image_bytes = await run_sync(s3_client.download_bytes, template.source_key)
        preview_key = f"templates/{template.id}/preview.jpg"
        template_json, preview_bytes = await run_sync(
            process_template_image,
            image_bytes,
            name=template.name,
            preview_key=preview_key,
        )
        await run_sync(s3_client.upload_bytes, preview_key, preview_bytes, "image/jpeg")
        json_key = f"templates/{template.id}/template.json"
        await run_sync(
            s3_client.upload_bytes,
            json_key,
            json.dumps(template_json.model_dump(mode="json"), indent=2).encode("utf-8"),
            "application/json",
        )

        template.preview_key = preview_key
        template.json_data = template_json.model_dump(mode="json")
        template.confidence = template_json.engine.confidence
        template.engine_version = template_json.engine.version
        template.error_message = None
        if template_json.engine.needs_review:
            template.status = TemplateStatus.needs_review.value
        else:
            template.status = TemplateStatus.ready.value
        template.updated_at = datetime.now(UTC)

        db.add(
            TemplateVersion(
                template_id=template.id,
                json_data=template.json_data,
                source="engine",
                note=f"engine {template.engine_version}",
            )
        )
        if job:
            job.status = "completed"
            job.result = {"status": template.status, "confidence": template.confidence}
            job.updated_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(template)
        invalidate_prefix("templates:")
        return template
    except Exception as exc:
        logger.exception("Template extraction failed for %s", template_id)
        template.status = TemplateStatus.failed.value
        template.error_message = _safe_error(exc)
        template.updated_at = datetime.now(UTC)
        if job:
            job.status = "failed"
            job.error_message = template.error_message
            job.updated_at = datetime.now(UTC)
        await db.commit()
        await db.refresh(template)
        invalidate_prefix("templates:")
        return template


async def list_templates(
    db: AsyncSession,
    *,
    page: int = 1,
    page_size: int = 20,
    status: str | None = None,
    tag: str | None = None,
    category: str | None = None,
) -> tuple[list[Template], int]:
    query = select(Template)
    count_query = select(func.count()).select_from(Template)
    if status:
        query = query.where(Template.status == status)
        count_query = count_query.where(Template.status == status)
    if tag:
        query = query.where(Template.tags.any(tag))
        count_query = count_query.where(Template.tags.any(tag))
    cat = normalize_category(category)
    if cat:
        if cat.lower() == UNCATEGORIZED:
            query = query.where(
                (Template.category.is_(None)) | (Template.category == "")
            )
            count_query = count_query.where(
                (Template.category.is_(None)) | (Template.category == "")
            )
        else:
            query = query.where(func.lower(Template.category) == cat.lower())
            count_query = count_query.where(func.lower(Template.category) == cat.lower())

    total = (await db.execute(count_query)).scalar_one()
    result = await db.execute(
        query.order_by(Template.created_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(result.scalars().all()), int(total)


async def list_categories(db: AsyncSession) -> list[str]:
    """Distinct non-empty categories for admin dropdown (case-preserved, sorted)."""
    result = await db.execute(
        select(Template.category)
        .where(Template.category.is_not(None), Template.category != "")
        .distinct()
        .order_by(Template.category.asc())
    )
    return [row[0] for row in result.all() if row[0]]


async def list_templates_grouped(
    db: AsyncSession,
    *,
    status: str | None = None,
) -> TemplateGroupedOut:
    query = select(Template)
    if status:
        query = query.where(Template.status == status)
    result = await db.execute(query.order_by(Template.created_at.desc()))
    templates = list(result.scalars().all())

    buckets: dict[str, list[TemplateSummaryOut]] = {}
    for t in templates:
        key = t.category.strip() if t.category and t.category.strip() else UNCATEGORIZED
        buckets.setdefault(key, []).append(template_to_summary(t))

    # Named categories A–Z, then uncategorized last
    names = sorted(k for k in buckets if k != UNCATEGORIZED)
    if UNCATEGORIZED in buckets:
        names.append(UNCATEGORIZED)

    groups = [
        TemplateCategoryGroup(category=name, items=buckets[name], total=len(buckets[name]))
        for name in names
    ]
    return TemplateGroupedOut(categories=groups, total=len(templates))


async def get_template(db: AsyncSession, template_id: uuid.UUID) -> Template | None:
    result = await db.execute(select(Template).where(Template.id == template_id))
    return result.scalar_one_or_none()


async def patch_template(
    db: AsyncSession, template: Template, payload: TemplatePatch
) -> Template:
    if payload.name is not None:
        template.name = payload.name
    if payload.tags is not None:
        template.tags = payload.tags
    if "category" in payload.model_fields_set:
        template.category = normalize_category(payload.category)
    if payload.status is not None:
        template.status = payload.status.value
    if payload.template_json is not None:
        data = payload.template_json.model_dump(mode="json")
        template.json_data = data
        template.schema_version = payload.template_json.schema_version
        if template.status == TemplateStatus.needs_review.value:
            template.status = TemplateStatus.ready.value
        db.add(
            TemplateVersion(
                template_id=template.id,
                json_data=data,
                source="manual",
                note="human patch",
            )
        )
        json_key = f"templates/{template.id}/template.json"
        await run_sync(
            s3_client.upload_bytes,
            json_key,
            json.dumps(data, indent=2).encode("utf-8"),
            "application/json",
        )
    template.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(template)
    invalidate_prefix("templates:")
    return template


async def delete_template(db: AsyncSession, template: Template) -> None:
    for key in (template.source_key, template.preview_key):
        if key:
            await run_sync(s3_client.delete_object, key)
    await run_sync(s3_client.delete_object, f"templates/{template.id}/template.json")
    await db.delete(template)
    await db.commit()
    invalidate_prefix("templates:")


async def reprocess_template(
    db: AsyncSession, template: Template, *, process_inline: bool | None = None
) -> Template:
    if process_inline is None:
        process_inline = settings.process_inline_default
    job = Job(type="template_extract", status="pending", input_ref=str(template.id))
    db.add(job)
    await db.commit()
    if process_inline:
        return await run_template_extraction(db, template.id)
    await enqueue_template_extraction(template.id)
    await db.refresh(template)
    return template
