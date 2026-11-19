import json
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.models.resume import Resume, ResumeVersion
from app.schemas.resume import ResumeContent, ResumeCreate, ResumeUpdate

settings = get_settings()


def _assert_content_size(content: dict) -> None:
    raw = json.dumps(content, default=str)
    if len(raw.encode("utf-8")) > settings.max_resume_content_bytes:
        raise HTTPException(
            status_code=413,
            detail=f"Resume content too large (max {settings.max_resume_content_bytes} bytes)",
        )


async def _assert_resume_quota(db: AsyncSession, device_id: str) -> None:
    count = (
        await db.execute(select(func.count()).select_from(Resume).where(Resume.device_id == device_id))
    ).scalar_one()
    if int(count) >= settings.max_resumes_per_device:
        raise HTTPException(
            status_code=429,
            detail=f"Resume limit reached ({settings.max_resumes_per_device} per device)",
        )


async def _prune_versions(db: AsyncSession, resume_id: uuid.UUID) -> None:
    result = await db.execute(
        select(ResumeVersion.id)
        .where(ResumeVersion.resume_id == resume_id)
        .order_by(ResumeVersion.created_at.desc())
        .offset(settings.max_resume_versions)
    )
    old_ids = [row[0] for row in result.all()]
    if old_ids:
        await db.execute(delete(ResumeVersion).where(ResumeVersion.id.in_(old_ids)))


async def create_resume(db: AsyncSession, device_id: str, payload: ResumeCreate) -> Resume:
    await _assert_resume_quota(db, device_id)
    content = payload.content.model_dump(mode="json")
    _assert_content_size(content)
    resume = Resume(
        device_id=device_id,
        template_id=payload.template_id,
        title=payload.title,
        content=content,
    )
    db.add(resume)
    await db.flush()
    db.add(
        ResumeVersion(
            resume_id=resume.id,
            content=resume.content,
            title=resume.title,
        )
    )
    await db.commit()
    await db.refresh(resume)
    return resume


async def list_resumes(
    db: AsyncSession,
    device_id: str,
    *,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[Resume], int]:
    count_q = select(func.count()).select_from(Resume).where(Resume.device_id == device_id)
    total = int((await db.execute(count_q)).scalar_one())
    result = await db.execute(
        select(Resume)
        .where(Resume.device_id == device_id)
        .order_by(Resume.updated_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    return list(result.scalars().all()), total


async def get_resume(db: AsyncSession, resume_id: uuid.UUID, device_id: str) -> Resume | None:
    result = await db.execute(
        select(Resume).where(Resume.id == resume_id, Resume.device_id == device_id)
    )
    return result.scalar_one_or_none()


async def update_resume(db: AsyncSession, resume: Resume, payload: ResumeUpdate) -> Resume:
    if payload.title is not None:
        resume.title = payload.title
    if payload.template_id is not None:
        resume.template_id = payload.template_id
    if payload.content is not None:
        content = payload.content.model_dump(mode="json")
        _assert_content_size(content)
        resume.content = content
        db.add(
            ResumeVersion(
                resume_id=resume.id,
                content=resume.content,
                title=resume.title,
            )
        )
        await db.flush()
        await _prune_versions(db, resume.id)
    resume.updated_at = datetime.now(UTC)
    await db.commit()
    await db.refresh(resume)
    return resume


async def delete_resume(db: AsyncSession, resume: Resume) -> None:
    await db.delete(resume)
    await db.commit()


async def duplicate_resume(db: AsyncSession, resume: Resume) -> Resume:
    await _assert_resume_quota(db, resume.device_id)
    copy = Resume(
        device_id=resume.device_id,
        template_id=resume.template_id,
        title=f"{resume.title} (copy)"[:255],
        content=resume.content,
    )
    db.add(copy)
    await db.flush()
    db.add(ResumeVersion(resume_id=copy.id, content=copy.content, title=copy.title))
    await db.commit()
    await db.refresh(copy)
    return copy


def empty_content() -> dict:
    return ResumeContent().model_dump(mode="json")
