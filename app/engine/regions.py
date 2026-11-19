import cv2
import numpy as np


def detect_regions(img: np.ndarray, layout: dict) -> list[dict]:
    """Find horizontal content bands, optionally scoped per column."""
    h, w = img.shape[:2]
    regions: list[dict] = []

    if layout.get("type") == "two_column" and layout.get("split_x"):
        split = int(layout["split_x"])
        side = layout.get("sidebar_side") or "left"
        if side == "left":
            regions.extend(_bands(img[:, :split], column_id="sidebar", x_offset=0))
            regions.extend(_bands(img[:, split:], column_id="main", x_offset=split))
        else:
            regions.extend(_bands(img[:, :split], column_id="main", x_offset=0))
            regions.extend(_bands(img[:, split:], column_id="sidebar", x_offset=split))
    else:
        regions.extend(_bands(img, column_id="main", x_offset=0))

    # Detect circular photo near top
    photo = _detect_photo(img)
    if photo:
        regions.insert(0, photo)

    return regions


def _bands(img: np.ndarray, column_id: str, x_offset: int) -> list[dict]:
    if img.size == 0:
        return []
    h, w = img.shape[:2]
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    ink = (gray < 210).astype(np.uint8)
    row_density = ink.mean(axis=1)
    threshold = max(float(row_density.mean()) * 0.35, 0.01)

    bands: list[dict] = []
    in_band = False
    start = 0
    for y, val in enumerate(row_density):
        if val > threshold and not in_band:
            in_band = True
            start = y
        elif val <= threshold and in_band:
            in_band = False
            if y - start > max(h * 0.015, 12):
                bands.append(
                    {
                        "column_id": column_id,
                        "x": x_offset,
                        "y": start,
                        "width": w,
                        "height": y - start,
                        "kind": "band",
                    }
                )
    if in_band and h - start > max(h * 0.015, 12):
        bands.append(
            {
                "column_id": column_id,
                "x": x_offset,
                "y": start,
                "width": w,
                "height": h - start,
                "kind": "band",
            }
        )

    # Mark short dense top bands as likely headings
    for b in bands:
        crop = gray[b["y"] : b["y"] + b["height"], :]
        if crop.size == 0:
            b["is_heading_candidate"] = False
            continue
        # Headings tend to be shorter vertically and darker
        b["is_heading_candidate"] = b["height"] < h * 0.06 and float(crop.mean()) < 170
    return bands


def _detect_photo(img: np.ndarray) -> dict | None:
    h, w = img.shape[:2]
    top = img[: int(h * 0.35), :]
    gray = cv2.cvtColor(top, cv2.COLOR_BGR2GRAY)
    gray = cv2.medianBlur(gray, 5)
    circles = cv2.HoughCircles(
        gray,
        cv2.HOUGH_GRADIENT,
        dp=1.2,
        minDist=80,
        param1=80,
        param2=40,
        minRadius=max(w // 20, 20),
        maxRadius=max(w // 5, 40),
    )
    if circles is None:
        return None
    circles = np.round(circles[0, :]).astype(int)
    x, y, r = circles[0]
    return {
        "column_id": "sidebar",
        "x": max(x - r, 0),
        "y": max(y - r, 0),
        "width": 2 * r,
        "height": 2 * r,
        "kind": "photo",
        "is_heading_candidate": False,
    }
