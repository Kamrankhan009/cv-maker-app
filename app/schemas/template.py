from datetime import datetime
from enum import Enum
from typing import Any
from uuid import UUID

from pydantic import BaseModel, Field


class TemplateStatus(str, Enum):
    processing = "processing"
    ready = "ready"
    needs_review = "needs_review"
    failed = "failed"


class ThemeColors(BaseModel):
    primary: str = "#1E3A5F"
    text: str = "#111827"
    muted: str = "#6B7280"
    background: str = "#FFFFFF"
    accent: str = "#2563EB"


class TypographySizes(BaseModel):
    name: int = 28
    section: int = 14
    body: int = 11


class ThemeTypography(BaseModel):
    heading: str = "Inter"
    body: str = "Inter"
    sizes: TypographySizes = Field(default_factory=TypographySizes)


class ThemeSpacing(BaseModel):
    page_margin: int = 24
    section_gap: int = 16
    item_gap: int = 10


class Theme(BaseModel):
    colors: ThemeColors = Field(default_factory=ThemeColors)
    typography: ThemeTypography = Field(default_factory=ThemeTypography)
    spacing: ThemeSpacing = Field(default_factory=ThemeSpacing)


class Column(BaseModel):
    id: str
    width_ratio: float = Field(ge=0.05, le=1.0)
    background: str | None = None
    sections: list[str] = Field(default_factory=list)


class Layout(BaseModel):
    type: str = "single_column"
    columns: list[Column] = Field(default_factory=list)


class HeaderSection(BaseModel):
    show_photo: bool = False
    name_style: str = "bold"
    title_under_name: bool = True


class ExperienceSection(BaseModel):
    item_layout: str = "title_company_dates"
    show_bullets: bool = True


class SkillsSection(BaseModel):
    display: str = "chips"


class SectionsConfig(BaseModel):
    header: HeaderSection = Field(default_factory=HeaderSection)
    experience: ExperienceSection = Field(default_factory=ExperienceSection)
    skills: SkillsSection = Field(default_factory=SkillsSection)


class EngineMeta(BaseModel):
    version: str = "1.0.0"
    confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    needs_review: bool = False


class TemplateMeta(BaseModel):
    name: str = "Untitled Template"
    page: str = "A4"
    orientation: str = "portrait"


class TemplateAssets(BaseModel):
    preview_image_key: str | None = None


class TemplateJson(BaseModel):
    schema_version: str = "1.0"
    meta: TemplateMeta = Field(default_factory=TemplateMeta)
    theme: Theme = Field(default_factory=Theme)
    layout: Layout = Field(default_factory=Layout)
    sections: SectionsConfig = Field(default_factory=SectionsConfig)
    engine: EngineMeta = Field(default_factory=EngineMeta)
    assets: TemplateAssets = Field(default_factory=TemplateAssets)
    engine_debug: dict[str, Any] | None = None


class TemplateCreateMeta(BaseModel):
    name: str | None = None
    tags: list[str] = Field(default_factory=list)
    category: str | None = Field(default=None, max_length=100)


class TemplatePatch(BaseModel):
    name: str | None = None
    tags: list[str] | None = None
    category: str | None = Field(default=None, max_length=100)
    template_json: TemplateJson | None = None
    status: TemplateStatus | None = None


class TemplateSummaryOut(BaseModel):
    """List card — no full template_json (keeps payloads small)."""

    id: UUID
    name: str
    status: TemplateStatus
    schema_version: str
    engine_version: str | None
    confidence: float | None
    tags: list[str]
    category: str | None = None
    preview_url: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TemplateOut(BaseModel):
    id: UUID
    name: str
    status: TemplateStatus
    schema_version: str
    engine_version: str | None
    confidence: float | None
    tags: list[str]
    category: str | None = None
    template_json: dict[str, Any] | None
    source_url: str | None = None
    preview_url: str | None = None
    error_message: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class TemplateListOut(BaseModel):
    items: list[TemplateSummaryOut]
    total: int
    page: int
    page_size: int


class CategoryListOut(BaseModel):
    categories: list[str]


class TemplateCategoryGroup(BaseModel):
    category: str
    items: list[TemplateSummaryOut]
    total: int


class TemplateGroupedOut(BaseModel):
    categories: list[TemplateCategoryGroup]
    total: int
