import logging
import re

import cv2
import numpy as np

from app.engine.dictionaries.section_keywords import SECTION_KEYWORDS

logger = logging.getLogger(__name__)

_OCR_AVAILABLE: bool | None = None


def _tesseract_available() -> bool:
    global _OCR_AVAILABLE
    if _OCR_AVAILABLE is not None:
        return _OCR_AVAILABLE
    try:
        import pytesseract

        pytesseract.get_tesseract_version()
        _OCR_AVAILABLE = True
    except Exception:
        _OCR_AVAILABLE = False
        logger.warning("Tesseract not available; using heuristic section labels")
    return _OCR_AVAILABLE


def label_regions(img: np.ndarray, regions: list[dict]) -> list[dict]:
    """Attach section ids to heading-like bands via OCR + keyword dictionary."""
    labeled: list[dict] = []
    used: set[str] = set()

    for region in regions:
        item = dict(region)
        if region.get("kind") == "photo":
            item["section_id"] = "photo"
            used.add("photo")
            labeled.append(item)
            continue

        text = ""
        if region.get("is_heading_candidate"):
            text = _ocr_band(img, region)
            section_id = _match_section(text, used)
            if section_id:
                item["section_id"] = section_id
                item["ocr_text"] = text
                used.add(section_id)
            else:
                item["section_id"] = None
                item["ocr_text"] = text
        else:
            item["section_id"] = None
            item["ocr_text"] = ""
        labeled.append(item)

    # Fill missing ordered defaults if OCR missed everything
    if not any(r.get("section_id") and r["section_id"] != "photo" for r in labeled):
        return _fallback_labels(labeled)

    return labeled


def _ocr_band(img: np.ndarray, region: dict) -> str:
    y, h = region["y"], region["height"]
    x, w = region["x"], region["width"]
    pad = 2
    crop = img[max(y - pad, 0) : y + h + pad, max(x - pad, 0) : x + w + pad]
    if crop.size == 0:
        return ""
    if not _tesseract_available():
        return ""
    try:
        import pytesseract

        gray = cv2.cvtColor(crop, cv2.COLOR_BGR2GRAY)
        gray = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)[1]
        # Upscale small heading crops
        gray = cv2.resize(gray, None, fx=2, fy=2, interpolation=cv2.INTER_CUBIC)
        text = pytesseract.image_to_string(gray, config="--psm 7")
        return re.sub(r"\s+", " ", text).strip()
    except Exception as exc:
        logger.debug("OCR failed: %s", exc)
        return ""


def _match_section(text: str, used: set[str]) -> str | None:
    if not text:
        return None
    normalized = re.sub(r"[^a-zA-ZÀ-ÿ\s]", "", text).lower().strip()
    if not normalized:
        return None
    for section_id, keywords in SECTION_KEYWORDS.items():
        if section_id in used:
            continue
        for kw in keywords:
            if kw in normalized or normalized in kw:
                return section_id
    return None


def _fallback_labels(regions: list[dict]) -> list[dict]:
    """Heuristic order when OCR is unavailable."""
    defaults_by_column = {
        "sidebar": ["photo", "contact", "skills", "languages"],
        "main": ["header", "summary", "experience", "education", "projects"],
    }
    counters = {"sidebar": 0, "main": 0}
    out: list[dict] = []
    for r in regions:
        item = dict(r)
        col = r.get("column_id") or "main"
        seq = defaults_by_column.get(col, defaults_by_column["main"])
        idx = counters.get(col, 0)
        if r.get("kind") == "photo":
            item["section_id"] = "photo"
        elif idx < len(seq):
            # Skip photo slot if already assigned
            while idx < len(seq) and seq[idx] == "photo" and r.get("kind") != "photo":
                idx += 1
            if idx < len(seq):
                item["section_id"] = seq[idx]
                idx += 1
            else:
                item["section_id"] = None
        else:
            item["section_id"] = None
        counters[col] = idx
        out.append(item)
    return out
