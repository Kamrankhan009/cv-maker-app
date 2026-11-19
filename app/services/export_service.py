import html
import uuid
from datetime import UTC, datetime, timedelta
from io import BytesIO

from fastapi import HTTPException
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import minio_client
from app.core.async_io import run_sync
from app.core.config import get_settings
from app.models.export import Export
from app.models.resume import Resume
from app.models.template import Template

settings = get_settings()


def _esc(value: object) -> str:
    return html.escape(str(value) if value is not None else "", quote=True)


def _hex_color(value: str, default: str = "#111827"):
    raw = (value or default).lstrip("#")
    if len(raw) != 6:
        raw = default.lstrip("#")
    return colors.HexColor(f"#{raw}")


async def _assert_export_quota(db: AsyncSession, device_id: str) -> None:
    since = datetime.now(UTC) - timedelta(hours=24)
    # Count exports for resumes owned by this device in last 24h
    q = (
        select(func.count())
        .select_from(Export)
        .join(Resume, Resume.id == Export.resume_id)
        .where(Resume.device_id == device_id, Export.created_at >= since)
    )
    count = int((await db.execute(q)).scalar_one())
    if count >= settings.max_exports_per_device_per_day:
        raise HTTPException(
            status_code=429,
            detail=f"Export limit reached ({settings.max_exports_per_device_per_day}/day)",
        )


def _build_pdf_bytes(resume: Resume, template: Template | None) -> bytes:
    theme = ((template.json_data or {}).get("theme") if template and template.json_data else None) or {}
    color_map = theme.get("colors") or {}
    primary = _hex_color(color_map.get("primary", "#1E3A5F"))
    text_color = _hex_color(color_map.get("text", "#111827"))
    muted = _hex_color(color_map.get("muted", "#6B7280"))

    buffer = BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    name_style = ParagraphStyle(
        "Name",
        parent=styles["Heading1"],
        textColor=primary,
        fontSize=22,
        spaceAfter=4,
    )
    section_style = ParagraphStyle(
        "Section",
        parent=styles["Heading2"],
        textColor=primary,
        fontSize=13,
        spaceBefore=12,
        spaceAfter=6,
    )
    body_style = ParagraphStyle(
        "Body",
        parent=styles["BodyText"],
        textColor=text_color,
        fontSize=10,
        leading=14,
    )
    muted_style = ParagraphStyle(
        "Muted",
        parent=body_style,
        textColor=muted,
        fontSize=9,
    )

    content = resume.content or {}
    basics = content.get("basics") or {}
    story = []

    story.append(Paragraph(_esc(basics.get("name") or resume.title or "Resume"), name_style))
    if basics.get("label"):
        story.append(Paragraph(_esc(basics["label"]), muted_style))
    contact_bits = [basics.get("email"), basics.get("phone"), basics.get("location")]
    contact_line = " · ".join(_esc(x) for x in contact_bits if x)
    if contact_line:
        story.append(Paragraph(contact_line, muted_style))
    story.append(Spacer(1, 8))

    if basics.get("summary"):
        story.append(Paragraph("Summary", section_style))
        story.append(Paragraph(_esc(basics["summary"]), body_style))

    if content.get("work"):
        story.append(Paragraph("Experience", section_style))
        for item in content["work"]:
            if item.get("visible") is False:
                continue
            head = f"<b>{_esc(item.get('position') or '')}</b> — {_esc(item.get('name') or '')}"
            story.append(Paragraph(head, body_style))
            dates = " – ".join(
                _esc(x) for x in [item.get("start_date"), item.get("end_date") or "Present"] if x
            )
            if dates:
                story.append(Paragraph(dates, muted_style))
            for bullet in item.get("summary") or []:
                story.append(Paragraph(f"• {_esc(bullet)}", body_style))

    if content.get("education"):
        story.append(Paragraph("Education", section_style))
        for item in content["education"]:
            if item.get("visible") is False:
                continue
            line = f"<b>{_esc(item.get('institution') or '')}</b>"
            if item.get("study_type") or item.get("area"):
                line += f" — {_esc(item.get('study_type') or '')} {_esc(item.get('area') or '')}"
            story.append(Paragraph(line, body_style))

    if content.get("skills"):
        story.append(Paragraph("Skills", section_style))
        skills = [
            _esc(s.get("name"))
            for s in content["skills"]
            if s.get("name") and s.get("visible") is not False
        ]
        if skills:
            story.append(Paragraph(", ".join(skills), body_style))

    if content.get("projects"):
        story.append(Paragraph("Projects", section_style))
        for item in content["projects"]:
            if item.get("visible") is False:
                continue
            story.append(Paragraph(f"<b>{_esc(item.get('name') or '')}</b>", body_style))
            if item.get("description"):
                story.append(Paragraph(_esc(item["description"]), body_style))

    doc.build(story)
    return buffer.getvalue()


async def export_resume_pdf(
    db: AsyncSession,
    resume: Resume,
    template: Template | None,
) -> Export:
    await _assert_export_quota(db, resume.device_id)
    pdf_bytes = await run_sync(_build_pdf_bytes, resume, template)

    export_id = uuid.uuid4()
    object_key = f"exports/{resume.id}/{export_id}.pdf"
    await run_sync(minio_client.upload_bytes, object_key, pdf_bytes, "application/pdf")

    export = Export(
        id=export_id,
        resume_id=resume.id,
        format="pdf",
        object_key=object_key,
        expires_at=datetime.now(UTC) + timedelta(hours=settings.export_ttl_hours),
    )
    db.add(export)
    await db.commit()
    await db.refresh(export)
    return export


def is_expired(export: Export) -> bool:
    return export.expires_at <= datetime.now(UTC)
