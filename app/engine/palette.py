import cv2
import numpy as np


def extract_palette(img: np.ndarray, k: int = 6) -> dict[str, str]:
    """K-means palette → semantic color roles."""
    small = cv2.resize(img, (160, 220), interpolation=cv2.INTER_AREA)
    data = small.reshape((-1, 3)).astype(np.float32)
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 20, 1.0)
    _compactness, labels, centers = cv2.kmeans(
        data, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS
    )
    centers = centers.astype(np.uint8)
    counts = np.bincount(labels.flatten(), minlength=k)
    order = np.argsort(-counts)
    colors_bgr = [tuple(int(x) for x in centers[i]) for i in order]
    colors_hex = [_bgr_to_hex(c) for c in colors_bgr]
    luminances = [_luminance(c) for c in colors_bgr]

    # Background = most frequent light-ish or most frequent overall if dark theme
    bg_idx = int(np.argmax(luminances)) if max(luminances) > 0.55 else 0
    background = colors_hex[bg_idx]

    # Text = darkest
    text_idx = int(np.argmin(luminances))
    text = colors_hex[text_idx]

    # Primary = saturated non-bg, non-text color with decent area
    primary = _pick_accent(colors_bgr, colors_hex, bg_idx, text_idx) or "#1E3A5F"
    accent = _pick_second_accent(colors_bgr, colors_hex, {bg_idx, text_idx}, primary) or primary

    muted = "#6B7280"
    for i, (hex_c, lum) in enumerate(zip(colors_hex, luminances)):
        if i in {bg_idx, text_idx}:
            continue
        if 0.35 < lum < 0.7:
            muted = hex_c
            break

    return {
        "primary": primary,
        "text": text,
        "muted": muted,
        "background": background,
        "accent": accent,
    }


def _bgr_to_hex(bgr: tuple[int, int, int]) -> str:
    b, g, r = bgr
    return f"#{r:02X}{g:02X}{b:02X}"


def _luminance(bgr: tuple[int, int, int]) -> float:
    b, g, r = [c / 255.0 for c in bgr]
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def _saturation(bgr: tuple[int, int, int]) -> float:
    b, g, r = [c / 255.0 for c in bgr]
    mx, mn = max(r, g, b), min(r, g, b)
    if mx == 0:
        return 0.0
    return (mx - mn) / mx


def _pick_accent(
    colors_bgr: list[tuple[int, int, int]],
    colors_hex: list[str],
    bg_idx: int,
    text_idx: int,
) -> str | None:
    best_i, best_score = None, -1.0
    for i, bgr in enumerate(colors_bgr):
        if i in {bg_idx, text_idx}:
            continue
        score = _saturation(bgr) * (1.0 - abs(_luminance(bgr) - 0.4))
        if score > best_score:
            best_score = score
            best_i = i
    return colors_hex[best_i] if best_i is not None else None


def _pick_second_accent(
    colors_bgr: list[tuple[int, int, int]],
    colors_hex: list[str],
    used: set[int],
    primary_hex: str,
) -> str | None:
    for i, hex_c in enumerate(colors_hex):
        if i in used or hex_c == primary_hex:
            continue
        if _saturation(colors_bgr[i]) > 0.25:
            return hex_c
    return None
