from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field

from app.core.config import get_settings


def _max_jd() -> int:
    return get_settings().max_job_description_chars


class AtsScoreRequest(BaseModel):
    resume_id: UUID | None = None
    content: dict[str, Any] | None = None
    job_description: str | None = Field(default=None, max_length=50_000)


class AtsIssue(BaseModel):
    code: str
    severity: str
    message: str


class AtsScoreResponse(BaseModel):
    score: float = Field(ge=0, le=100)
    issues: list[AtsIssue] = Field(default_factory=list)
    checks: dict[str, Any] = Field(default_factory=dict)


class AtsGapRequest(BaseModel):
    resume_id: UUID | None = None
    content: dict[str, Any] | None = None
    job_description: str = Field(max_length=50_000)


class AtsGapResponse(BaseModel):
    match_rate: float = Field(ge=0, le=100)
    matched_keywords: list[str] = Field(default_factory=list)
    missing_keywords: list[str] = Field(default_factory=list)
    resume_keywords: list[str] = Field(default_factory=list)
