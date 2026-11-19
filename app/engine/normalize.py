import cv2
import numpy as np


A4_RATIO = 210 / 297  # width / height
TARGET_HEIGHT = 1400


def normalize_image(image_bytes: bytes) -> np.ndarray:
    """Decode, deskew lightly, and resize toward A4 portrait proportions."""
    arr = np.frombuffer(image_bytes, dtype=np.uint8)
    img = cv2.imdecode(arr, cv2.IMREAD_COLOR)
    if img is None:
        raise ValueError("Could not decode image")

    img = _deskew(img)
    h, w = img.shape[:2]
    scale = TARGET_HEIGHT / max(h, 1)
    new_w = max(int(w * scale), 1)
    new_h = TARGET_HEIGHT
    img = cv2.resize(img, (new_w, new_h), interpolation=cv2.INTER_AREA)

    # Soft denoise without destroying text edges
    img = cv2.bilateralFilter(img, d=5, sigmaColor=50, sigmaSpace=50)
    return img


def _deskew(img: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    gray = cv2.bitwise_not(gray)
    thresh = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU)[1]
    coords = np.column_stack(np.where(thresh > 0))
    if coords.size == 0:
        return img
    angle = cv2.minAreaRect(coords)[-1]
    if angle < -45:
        angle = -(90 + angle)
    else:
        angle = -angle
    if abs(angle) < 0.5 or abs(angle) > 15:
        return img
    h, w = img.shape[:2]
    m = cv2.getRotationMatrix2D((w // 2, h // 2), angle, 1.0)
    return cv2.warpAffine(img, m, (w, h), flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE)
