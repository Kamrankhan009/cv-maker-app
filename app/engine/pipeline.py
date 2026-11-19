import logging
from io import BytesIO

import cv2
from PIL import Image

from app.engine.assemble import assemble_template_json
from app.engine.layout import detect_layout
from app.engine.normalize import normalize_image
from app.engine.ocr_labels import label_regions
from app.engine.palette import extract_palette
from app.engine.regions import detect_regions
from app.schemas.template import TemplateJson

logger = logging.getLogger(__name__)


def process_template_image(
    image_bytes: bytes,
    *,
    name: str = "Untitled Template",
    preview_key: str | None = None,
) -> tuple[TemplateJson, bytes]:
    """
    Run the full deterministic template engine.
    Returns (TemplateJson, preview_jpeg_bytes).
    """
    img = normalize_image(image_bytes)
    colors = extract_palette(img)
    layout = detect_layout(img)
    regions = detect_regions(img, layout)
    labeled = label_regions(img, regions)
    template = assemble_template_json(
        name=name,
        colors=colors,
        layout=layout,
        regions=labeled,
        preview_key=preview_key,
    )
    preview = _make_preview(img)
    logger.info(
        "Engine processed template name=%s layout=%s confidence=%s",
        name,
        template.layout.type,
        template.engine.confidence,
    )
    return template, preview


def _make_preview(img) -> bytes:
    # Convert BGR → RGB and encode JPEG thumbnail
    rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
    pil = Image.fromarray(rgb)
    pil.thumbnail((600, 850))
    buf = BytesIO()
    pil.save(buf, format="JPEG", quality=85)
    return buf.getvalue()
