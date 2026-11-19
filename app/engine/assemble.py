from app.core.config import get_settings
from app.engine.dictionaries.section_keywords import MAIN_SECTIONS, SIDEBAR_SECTIONS
from app.schemas.template import TemplateJson


def assemble_template_json(
    *,
    name: str,
    colors: dict[str, str],
    layout: dict,
    regions: list[dict],
    preview_key: str | None = None,
) -> TemplateJson:
    settings = get_settings()
    show_photo = any(r.get("section_id") == "photo" or r.get("kind") == "photo" for r in regions)
    show_bullets = _detect_bullets(regions)
    skills_display = "chips" if _likely_chips(regions) else "list"

    columns = _build_columns(layout, regions, colors)
    layout_type = layout.get("type") or "single_column"
    if layout_type == "header_sidebar":
        layout_type = "two_column" if len(columns) > 1 else "single_column"

    confidence = _compute_confidence(layout, regions, colors)
    needs_review = confidence < settings.confidence_review_threshold

    typography_sizes = _typography_from_regions(regions)

    payload = {
        "schema_version": "1.0",
        "meta": {"name": name, "page": "A4", "orientation": "portrait"},
        "theme": {
            "colors": colors,
            "typography": {
                "heading": "Inter",
                "body": "Inter",
                "sizes": typography_sizes,
            },
            "spacing": {"page_margin": 24, "section_gap": 16, "item_gap": 10},
        },
        "layout": {"type": layout_type, "columns": columns},
        "sections": {
            "header": {
                "show_photo": show_photo and layout_type == "single_column",
                "name_style": "bold",
                "title_under_name": True,
            },
            "experience": {
                "item_layout": "title_company_dates",
                "show_bullets": show_bullets,
            },
            "skills": {"display": skills_display},
        },
        "engine": {
            "version": settings.engine_version,
            "confidence": confidence,
            "needs_review": needs_review,
        },
        "assets": {"preview_image_key": preview_key},
        "engine_debug": {
            "regions": [
                {
                    "column_id": r.get("column_id"),
                    "section_id": r.get("section_id"),
                    "x": _py(r.get("x")),
                    "y": _py(r.get("y")),
                    "width": _py(r.get("width")),
                    "height": _py(r.get("height")),
                    "kind": r.get("kind"),
                    "ocr_text": r.get("ocr_text"),
                }
                for r in regions
            ],
            "layout_raw": {
                "type": layout.get("type"),
                "split_x": _py(layout.get("split_x")),
                "sidebar_side": layout.get("sidebar_side"),
                "confidence": _py(layout.get("confidence")),
            },
        },
    }
    return TemplateJson.model_validate(payload)


def _py(value):
    """Convert numpy scalars to plain Python types for JSON serialization."""
    if value is None:
        return None
    if hasattr(value, "item"):
        try:
            return value.item()
        except Exception:
            return value
    if isinstance(value, (float, int, str, bool)):
        return value
    try:
        return int(value)
    except (TypeError, ValueError):
        try:
            return float(value)
        except (TypeError, ValueError):
            return value


def _build_columns(layout: dict, regions: list[dict], colors: dict[str, str]) -> list[dict]:
    ratios = [float(x) for x in (layout.get("width_ratios") or [1.0])]
    if layout.get("type") != "two_column" or len(ratios) < 2:
        sections = _ordered_sections(regions, column_id="main")
        if not sections:
            sections = ["header", "summary", "experience", "education", "skills"]
        if "header" not in sections:
            sections = ["header", *sections]
        return [{"id": "main", "width_ratio": 1.0, "background": "background", "sections": sections}]

    side = layout.get("sidebar_side") or "left"
    left_ratio, right_ratio = float(ratios[0]), float(ratios[1])
    sidebar_sections = _ordered_sections(regions, column_id="sidebar")
    main_sections = _ordered_sections(regions, column_id="main")

    if not sidebar_sections:
        sidebar_sections = ["photo", "contact", "skills", "languages"]
    if not main_sections:
        main_sections = ["header", "summary", "experience", "education", "projects"]
    if "header" not in main_sections:
        main_sections = ["header", *main_sections]

    # Prefer known sidebar/main membership
    sidebar_sections = [s for s in sidebar_sections if s in SIDEBAR_SECTIONS or s == "photo"] or sidebar_sections
    main_sections = [s for s in main_sections if s in MAIN_SECTIONS or s not in SIDEBAR_SECTIONS] or main_sections

    sidebar_col = {
        "id": "sidebar",
        "width_ratio": left_ratio if side == "left" else right_ratio,
        "background": "primary",
        "sections": sidebar_sections,
    }
    main_col = {
        "id": "main",
        "width_ratio": right_ratio if side == "left" else left_ratio,
        "background": "background",
        "sections": main_sections,
    }
    return [sidebar_col, main_col] if side == "left" else [main_col, sidebar_col]


def _ordered_sections(regions: list[dict], column_id: str) -> list[str]:
    seen: list[str] = []
    for r in sorted(
        (x for x in regions if x.get("column_id") == column_id),
        key=lambda x: x.get("y", 0),
    ):
        sid = r.get("section_id")
        if sid and sid not in seen:
            seen.append(sid)
    return seen


def _detect_bullets(regions: list[dict]) -> bool:
    # Without deep glyph analysis, default True for experience-heavy layouts
    return any(r.get("section_id") == "experience" for r in regions) or True


def _likely_chips(regions: list[dict]) -> bool:
    skills = [r for r in regions if r.get("section_id") == "skills"]
    if not skills:
        return True
    # Short skills bands often imply chip layouts
    return all(r.get("height", 100) < 120 for r in skills)


def _typography_from_regions(regions: list[dict]) -> dict[str, int]:
    heights = [r.get("height", 0) for r in regions if r.get("is_heading_candidate")]
    if not heights:
        return {"name": 28, "section": 14, "body": 11}
    avg = sum(heights) / len(heights)
    section = max(12, min(18, int(avg * 0.08)))
    name = max(22, min(36, section + 12))
    body = max(10, section - 3)
    return {"name": name, "section": section, "body": body}


def _compute_confidence(layout: dict, regions: list[dict], colors: dict[str, str]) -> float:
    scores = []
    scores.append(float(layout.get("confidence") or 0.6))
    labeled = [r for r in regions if r.get("section_id")]
    if regions:
        scores.append(min(1.0, len(labeled) / max(len(regions) * 0.5, 1)))
    else:
        scores.append(0.3)
    if colors.get("primary") and colors.get("background"):
        scores.append(0.85)
    return round(sum(scores) / len(scores), 3)
