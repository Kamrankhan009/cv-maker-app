import numpy as np
import cv2
import pytest

from app.engine.layout import detect_layout
from app.engine.normalize import normalize_image
from app.engine.palette import extract_palette
from app.engine.pipeline import process_template_image
from app.engine.regions import detect_regions
from app.schemas.template import TemplateJson
from app.services.ats_service import keyword_gap, score_resume


def _make_sample_cv_image(two_column: bool = True) -> bytes:
    h, w = 1400, 990
    img = np.ones((h, w, 3), dtype=np.uint8) * 255
    if two_column:
        img[:, :320] = (80, 50, 30)
        cv2.rectangle(img, (40, 80), (280, 120), (255, 255, 255), -1)
        cv2.rectangle(img, (40, 200), (280, 230), (255, 255, 255), -1)
        cv2.rectangle(img, (40, 400), (280, 430), (255, 255, 255), -1)
        cv2.circle(img, (160, 160), 55, (200, 180, 160), -1)
    cv2.rectangle(img, (360 if two_column else 80, 60), (900, 110), (30, 30, 30), -1)
    cv2.rectangle(img, (360 if two_column else 80, 180), (700, 210), (40, 40, 40), -1)
    cv2.rectangle(img, (360 if two_column else 80, 400), (720, 430), (40, 40, 40), -1)
    cv2.rectangle(img, (360 if two_column else 80, 700), (680, 730), (40, 40, 40), -1)
    ok, buf = cv2.imencode(".png", img)
    assert ok
    return buf.tobytes()


def test_process_template_image_returns_valid_json():
    raw = _make_sample_cv_image()
    template, preview = process_template_image(raw, name="Test Blue")
    assert isinstance(template, TemplateJson)
    assert template.schema_version == "1.0"
    assert template.meta.name == "Test Blue"
    assert template.layout.type in {"single_column", "two_column", "header_sidebar"}
    assert len(template.layout.columns) >= 1
    assert template.theme.colors.primary.startswith("#")
    assert template.engine.version
    assert 0 <= template.engine.confidence <= 1
    assert preview[:2] == b"\xff\xd8"


def test_process_single_column_image():
    raw = _make_sample_cv_image(two_column=False)
    template, _ = process_template_image(raw, name="Single")
    assert template.layout.columns
    assert sum(c.width_ratio for c in template.layout.columns) == pytest.approx(1.0, abs=0.05)


def test_normalize_and_palette_and_layout():
    raw = _make_sample_cv_image()
    img = normalize_image(raw)
    assert img.ndim == 3
    colors = extract_palette(img)
    for key in ("primary", "text", "muted", "background", "accent"):
        assert key in colors
        assert colors[key].startswith("#")
    layout = detect_layout(img)
    assert "type" in layout
    regions = detect_regions(img, layout)
    assert isinstance(regions, list)


def test_invalid_image_raises():
    with pytest.raises(ValueError):
        process_template_image(b"not-an-image")


def test_ats_score_and_gap():
    content = {
        "basics": {
            "name": "Ada Lovelace",
            "email": "ada@example.com",
            "phone": "+1 555",
            "summary": "Mathematician and early computing pioneer with strong analytical skills.",
        },
        "work": [
            {
                "name": "Analytical Engines",
                "position": "Engineer",
                "summary": ["Designed algorithms", "Wrote documentation"],
            }
        ],
        "education": [{"institution": "University", "area": "Math"}],
        "skills": [{"name": "Python"}, {"name": "Algorithms"}, {"name": "Writing"}],
    }
    scored = score_resume(content, "Looking for Python engineer with algorithms experience")
    assert scored.score > 50
    gap = keyword_gap(content, "Python Algorithms Docker Kubernetes")
    assert "python" in gap.matched_keywords or "algorithms" in gap.matched_keywords
    assert isinstance(gap.missing_keywords, list)


def test_template_json_schema_validation():
    tpl = TemplateJson.model_validate(
        {
            "schema_version": "1.0",
            "meta": {"name": "X"},
            "theme": {"colors": {"primary": "#000000"}},
            "layout": {
                "type": "single_column",
                "columns": [{"id": "main", "width_ratio": 1.0, "sections": ["header"]}],
            },
        }
    )
    assert tpl.layout.columns[0].id == "main"
