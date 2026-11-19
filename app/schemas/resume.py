from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field, field_validator


class ProfileLink(BaseModel):
    network: str = Field(max_length=64)
    url: str = Field(max_length=2048)
    username: str | None = Field(default=None, max_length=128)


class Basics(BaseModel):
    name: str = Field(default="", max_length=200)
    label: str | None = Field(default=None, max_length=200)
    image: str | None = Field(default=None, max_length=2048)
    email: EmailStr | None = None
    phone: str | None = Field(default=None, max_length=64)
    url: str | None = Field(default=None, max_length=2048)
    summary: str | None = Field(default=None, max_length=5000)
    location: str | None = Field(default=None, max_length=200)
    profiles: list[ProfileLink] = Field(default_factory=list, max_length=20)


class WorkItem(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    name: str = Field(default="", max_length=200)
    position: str = Field(default="", max_length=200)
    start_date: str | None = Field(default=None, max_length=32)
    end_date: str | None = Field(default=None, max_length=32)
    summary: list[str] = Field(default_factory=list, max_length=40)
    keywords: list[str] = Field(default_factory=list, max_length=40)
    visible: bool = True

    @field_validator("summary", "keywords")
    @classmethod
    def _cap_strings(cls, v: list[str]) -> list[str]:
        return [str(x)[:500] for x in v]


class EducationItem(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    institution: str = Field(default="", max_length=200)
    area: str | None = Field(default=None, max_length=200)
    study_type: str | None = Field(default=None, max_length=100)
    start_date: str | None = Field(default=None, max_length=32)
    end_date: str | None = Field(default=None, max_length=32)
    score: str | None = Field(default=None, max_length=64)
    visible: bool = True


class SkillItem(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    name: str = Field(default="", max_length=100)
    level: str | None = Field(default=None, max_length=64)
    keywords: list[str] = Field(default_factory=list, max_length=40)
    visible: bool = True


class ProjectItem(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    name: str = Field(default="", max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    start_date: str | None = Field(default=None, max_length=32)
    end_date: str | None = Field(default=None, max_length=32)
    highlights: list[str] = Field(default_factory=list, max_length=40)
    keywords: list[str] = Field(default_factory=list, max_length=40)
    visible: bool = True


class CertificateItem(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    name: str = Field(default="", max_length=200)
    issuer: str | None = Field(default=None, max_length=200)
    date: str | None = Field(default=None, max_length=32)
    visible: bool = True


class LanguageItem(BaseModel):
    id: str | None = Field(default=None, max_length=64)
    language: str = Field(default="", max_length=100)
    fluency: str | None = Field(default=None, max_length=64)
    visible: bool = True


class ResumeContent(BaseModel):
    basics: Basics = Field(default_factory=Basics)
    work: list[WorkItem] = Field(default_factory=list, max_length=40)
    education: list[EducationItem] = Field(default_factory=list, max_length=20)
    skills: list[SkillItem] = Field(default_factory=list, max_length=60)
    projects: list[ProjectItem] = Field(default_factory=list, max_length=30)
    certificates: list[CertificateItem] = Field(default_factory=list, max_length=30)
    languages: list[LanguageItem] = Field(default_factory=list, max_length=20)
    custom_sections: list[dict[str, Any]] = Field(default_factory=list, max_length=10)


class ResumeCreate(BaseModel):
    title: str = Field(default="My Resume", max_length=255)
    template_id: UUID | None = None
    content: ResumeContent = Field(default_factory=ResumeContent)


class ResumeUpdate(BaseModel):
    title: str | None = Field(default=None, max_length=255)
    template_id: UUID | None = None
    content: ResumeContent | None = None


class ResumeOut(BaseModel):
    id: UUID
    device_id: str
    template_id: UUID | None
    title: str
    content: dict[str, Any]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ResumeListOut(BaseModel):
    items: list[ResumeOut]
    total: int
    page: int
    page_size: int
