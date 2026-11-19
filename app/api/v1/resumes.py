from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_api_key, require_device_id
from app.core.db import get_db
from app.schemas.resume import ResumeCreate, ResumeListOut, ResumeOut, ResumeUpdate
from app.services import resume_service

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
async def create_resume(
    payload: ResumeCreate,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> ResumeOut:
    return await resume_service.create_resume(db, device_id, payload)


@router.get("", response_model=ResumeListOut)
async def list_resumes(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> ResumeListOut:
    items, total = await resume_service.list_resumes(
        db, device_id, page=page, page_size=page_size
    )
    return ResumeListOut(items=items, total=total, page=page, page_size=page_size)


@router.get("/{resume_id}", response_model=ResumeOut)
async def get_resume(
    resume_id: UUID,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> ResumeOut:
    resume = await resume_service.get_resume(db, resume_id, device_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    return resume


@router.patch("/{resume_id}", response_model=ResumeOut)
async def update_resume(
    resume_id: UUID,
    payload: ResumeUpdate,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> ResumeOut:
    resume = await resume_service.get_resume(db, resume_id, device_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    return await resume_service.update_resume(db, resume, payload)


@router.post("/{resume_id}/duplicate", response_model=ResumeOut, status_code=status.HTTP_201_CREATED)
async def duplicate_resume(
    resume_id: UUID,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> ResumeOut:
    resume = await resume_service.get_resume(db, resume_id, device_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    return await resume_service.duplicate_resume(db, resume)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_resume(
    resume_id: UUID,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> None:
    resume = await resume_service.get_resume(db, resume_id, device_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    await resume_service.delete_resume(db, resume)
