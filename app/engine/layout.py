import cv2
import numpy as np


def detect_layout(img: np.ndarray) -> dict:
    """Detect single vs two-column structure via vertical ink projection."""
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    # Ink = darker pixels
    ink = (gray < 200).astype(np.uint8)
    # Ignore very top header band a bit for column detection
    band = ink[int(h * 0.08) : int(h * 0.95), :]
    col_sums = band.sum(axis=0).astype(np.float64)
    # Smooth
    kernel = np.ones(max(w // 40, 3)) / max(w // 40, 3)
    smooth = np.convolve(col_sums, kernel, mode="same")
    max_v = smooth.max() if smooth.max() > 0 else 1.0
    norm = smooth / max_v

    # Find a low-ink valley in the middle third
    left, right = int(w * 0.25), int(w * 0.75)
    mid_region = norm[left:right]
    if mid_region.size == 0:
        return _single(w)

    valley_rel = int(np.argmin(mid_region))
    valley_x = left + valley_rel
    valley_val = float(mid_region[valley_rel])

    # Also check left-heavy colored sidebar via mean color difference
    left_ratio_candidate = valley_x / w
    sidebar_left = _is_colored_sidebar(img, side="left")
    sidebar_right = _is_colored_sidebar(img, side="right")

    if valley_val < 0.22 and 0.22 <= left_ratio_candidate <= 0.45:
        return {
            "type": "two_column",
            "split_x": valley_x,
            "sidebar_side": "left",
            "width_ratios": [round(left_ratio_candidate, 3), round(1 - left_ratio_candidate, 3)],
            "confidence": round(1.0 - valley_val, 3),
        }

    if valley_val < 0.22 and 0.55 <= left_ratio_candidate <= 0.78:
        right_ratio = 1 - left_ratio_candidate
        return {
            "type": "two_column",
            "split_x": valley_x,
            "sidebar_side": "right",
            "width_ratios": [round(left_ratio_candidate, 3), round(right_ratio, 3)],
            "confidence": round(1.0 - valley_val, 3),
        }

    if sidebar_left:
        ratio = 0.32
        return {
            "type": "two_column",
            "split_x": int(w * ratio),
            "sidebar_side": "left",
            "width_ratios": [ratio, round(1 - ratio, 3)],
            "confidence": 0.7,
        }

    if sidebar_right:
        ratio = 0.68
        return {
            "type": "two_column",
            "split_x": int(w * ratio),
            "sidebar_side": "right",
            "width_ratios": [ratio, round(1 - ratio, 3)],
            "confidence": 0.7,
        }

    result = _single(w)
    # Header band detection
    row_sums = ink.sum(axis=1).astype(np.float64)
    top = row_sums[: int(h * 0.2)]
    if top.size and top.mean() > row_sums.mean() * 0.6:
        result["type"] = "header_sidebar" if sidebar_left or sidebar_right else "single_column"
    return result


def _single(w: int) -> dict:
    return {
        "type": "single_column",
        "split_x": w,
        "sidebar_side": None,
        "width_ratios": [1.0],
        "confidence": 0.75,
    }


def _is_colored_sidebar(img: np.ndarray, side: str = "left", ratio: float = 0.3) -> bool:
    h, w = img.shape[:2]
    if side == "left":
        region = img[:, : int(w * ratio)]
        rest = img[:, int(w * ratio) :]
    else:
        region = img[:, int(w * (1 - ratio)) :]
        rest = img[:, : int(w * (1 - ratio))]
    if region.size == 0 or rest.size == 0:
        return False
    mean_r = region.reshape(-1, 3).mean(axis=0)
    mean_rest = rest.reshape(-1, 3).mean(axis=0)
    delta = float(np.linalg.norm(mean_r - mean_rest))
    # Colored sidebars differ strongly from main paper white
    return delta > 45
