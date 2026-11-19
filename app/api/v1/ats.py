from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import require_api_key, require_device_id
from app.core.config import get_settings
from app.core.db import get_db
from app.schemas.ats import AtsGapRequest, AtsGapResponse, AtsScoreRequest, AtsScoreResponse
from app.services import ats_service, resume_service

router = APIRouter(prefix="/ats", tags=["ats"])
settings = get_settings()


async def _resolve_content(db: AsyncSession, device_id: str, resume_id, content) -> dict:
    if content is not None:
        return content
    if resume_id is None:
        raise HTTPException(status_code=400, detail="Provide resume_id or content")
    resume = await resume_service.get_resume(db, resume_id, device_id)
    if not resume:
        raise HTTPException(status_code=404, detail="Resume not found")
    return resume.content or {}


def _clip_jd(job_description: str | None) -> str | None:
    if job_description is None:
        return None
    limit = settings.max_job_description_chars
    return job_description[:limit]


@router.post("/score", response_model=AtsScoreResponse)
async def score(
    payload: AtsScoreRequest,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> AtsScoreResponse:
    content = await _resolve_content(db, device_id, payload.resume_id, payload.content)
    return ats_service.score_resume(content, _clip_jd(payload.job_description))


@router.post("/gap", response_model=AtsGapResponse)
async def gap(
    payload: AtsGapRequest,
    db: AsyncSession = Depends(get_db),
    _api_key: str = Depends(require_api_key),
    device_id: str = Depends(require_device_id),
) -> AtsGapResponse:
    content = await _resolve_content(db, device_id, payload.resume_id, payload.content)
    return ats_service.keyword_gap(content, _clip_jd(payload.job_description) or "")
