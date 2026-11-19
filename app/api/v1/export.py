from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_api_key, require_device_id
from app.core import minio_client
from app.core.db import get_db
from app.models.export import Export
from app.models.template import Template
from app.services import export_service, resume_service

router = APIRouter(prefix="/export", tags=["export"])


class ExportOut(BaseModel):
    id: UUID
    resume_id: UUID
    format: str
    download_url: str | None
    expires_at: str | None = None

    model_config = {"from_attributes": True}


class ExportPdfRequest(BaseModel):
    resume_id: UUID


@router.post("/pdf", response_model=ExportOut)
async def export_pdf(
    payload: ExportPdfRequest,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> ExportOut:
    resume = await resume_service.get_resume(db, payload.resume_id, device_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")

    template = None
    if resume.template_id:
        result = await db.execute(select(Template).where(Template.id == resume.template_id))
        template = result.scalar_one_or_none()

    export = await export_service.export_resume_pdf(db, resume, template)
    return ExportOut(
        id=export.id,
        resume_id=export.resume_id,
        format=export.format,
        download_url=minio_client.presigned_get_url(export.object_key),
        expires_at=export.expires_at.isoformat(),
    )


@router.get("/{export_id}", response_model=ExportOut)
async def get_export(
    export_id: UUID,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> ExportOut:
    result = await db.execute(select(Export).where(Export.id == export_id))
    export = result.scalar_one_or_none()
    if not export:
        raise HTTPException(status_code=404, detail="Export not found")
    resume = await resume_service.get_resume(db, export.resume_id, device_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Export not found")
    if export_service.is_expired(export):
        raise HTTPException(status_code=410, detail="Export expired")
    return ExportOut(
        id=export.id,
        resume_id=export.resume_id,
        format=export.format,
        download_url=minio_client.presigned_get_url(export.object_key),
        expires_at=export.expires_at.isoformat(),
    )
