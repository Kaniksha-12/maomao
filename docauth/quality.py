"""Photo quality gate: is this photo good enough to judge at all?

All metrics are classical image processing - Laplacian variance for blur,
clipped-pixel fraction for glare, Hough line angle for skew, contour geometry
for perspective. Nothing here is learned or trained.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from . import codes
from .config import Config

TARGET_LONG_SIDE = 1200


# --------------------------------------------------------------------------
# helpers
# --------------------------------------------------------------------------
def _resize_for_metrics(gray: np.ndarray) -> Tuple[np.ndarray, float]:
    h, w = gray.shape[:2]
    scale = TARGET_LONG_SIDE / float(max(h, w))
    if scale == 1.0:
        return gray, 1.0
    interp = cv2.INTER_AREA if scale < 1 else cv2.INTER_CUBIC
    return cv2.resize(gray, (int(round(w * scale)), int(round(h * scale))), interpolation=interp), scale


def blur_metric(gray: np.ndarray) -> float:
    """Variance of the Laplacian, measured on a fixed-size copy.

    Resizing first matters: the raw value grows with resolution, so an
    un-normalised number cannot be compared between a 2 MP and a 12 MP photo.
    """
    g, _ = _resize_for_metrics(gray)
    return float(cv2.Laplacian(g, cv2.CV_64F).var())


def glare_metric(bgr: np.ndarray) -> float:
    """Fraction of pixels clipped to white in every channel.

    Paper photographed normally sits around 190-235; a specular highlight
    clips to 255. This deliberately measures *clipping*, not "brightness", so
    that white paper does not count as glare.
    """
    small = cv2.resize(bgr, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA)
    mn = small.min(axis=2)
    return float((mn >= 252).mean())


def _document_quad(bgr: np.ndarray) -> Optional[np.ndarray]:
    """Largest 4-point contour, roughly a page. None if nothing page-like."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    gray = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(gray, 50, 150)
    edges = cv2.dilate(edges, np.ones((3, 3), np.uint8), iterations=1)
    contours, _ = cv2.findContours(edges, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
    if not contours:
        return None
    h, w = gray.shape[:2]
    img_area = float(h * w)
    best = None
    best_area = 0.0
    for c in contours:
        area = cv2.contourArea(c)
        if area < 0.12 * img_area:
            continue
        peri = cv2.arcLength(c, True)
        approx = cv2.approxPolyDP(c, 0.02 * peri, True)
        if len(approx) == 4 and area > best_area:
            best, best_area = approx.reshape(4, 2).astype(np.float32), area
    return best


def _order_quad(pts: np.ndarray) -> np.ndarray:
    """TL, TR, BR, BL order."""
    s = pts.sum(axis=1)
    d = np.diff(pts, axis=1).ravel()
    ordered = np.zeros((4, 2), dtype=np.float32)
    ordered[0] = pts[np.argmin(s)]
    ordered[2] = pts[np.argmax(s)]
    ordered[1] = pts[np.argmin(d)]
    ordered[3] = pts[np.argmax(d)]
    return ordered


def skew_metric(bgr: np.ndarray) -> Tuple[float, str]:
    """Dominant tilt in degrees (positive = clockwise) and how it was found."""
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    g, _ = _resize_for_metrics(gray)
    edges = cv2.Canny(g, 60, 180)
    lines = cv2.HoughLinesP(
        edges, 1, np.pi / 180.0, threshold=90,
        minLineLength=int(g.shape[1] * 0.18), maxLineGap=8,
    )
    angles: List[float] = []
    if lines is not None:
        for x1, y1, x2, y2 in np.asarray(lines).reshape(-1, 4):
            ang = np.degrees(np.arctan2(y2 - y1, x2 - x1))
            if -25.0 <= ang <= 25.0:
                length = float(np.hypot(x2 - x1, y2 - y1))
                angles.extend([ang] * max(1, int(length // 20)))
    if len(angles) >= 5:
        return float(np.median(angles)), "hough"
    quad = _document_quad(bgr)
    if quad is not None:
        rect = cv2.minAreaRect(quad)
        ang = rect[2]
        if ang > 45:
            ang -= 90
        if ang < -45:
            ang += 90
        return float(ang), "contour"
    return 0.0, "none"


def perspective_metric(quad: Optional[np.ndarray]) -> float:
    """Largest deviation from a square corner, in degrees."""
    if quad is None:
        return 0.0
    q = _order_quad(quad)
    worst = 0.0
    for i in range(4):
        a, b, c = q[(i - 1) % 4], q[i], q[(i + 1) % 4]
        v1, v2 = a - b, c - b
        n1, n2 = np.linalg.norm(v1), np.linalg.norm(v2)
        if n1 < 1e-6 or n2 < 1e-6:
            continue
        cosang = float(np.clip(np.dot(v1, v2) / (n1 * n2), -1.0, 1.0))
        worst = max(worst, abs(90.0 - np.degrees(np.arccos(cosang))))
    return worst


def _touches_border(quad: np.ndarray, shape: Tuple[int, int], margin: int = 4) -> bool:
    h, w = shape
    for x, y in quad:
        if x <= margin or y <= margin or x >= w - 1 - margin or y >= h - 1 - margin:
            return True
    return False


# --------------------------------------------------------------------------
# main entry
# --------------------------------------------------------------------------
def analyse(bgr: np.ndarray, cfg: Config) -> dict:
    """Return the `capture` object plus the reasons it produced."""
    reasons: List[dict] = []
    h, w = bgr.shape[:2]
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    blur = blur_metric(gray)
    glare = glare_metric(bgr)
    skew, skew_source = skew_metric(bgr)
    quad = _document_quad(bgr)
    persp = perspective_metric(quad)
    contrast = float(gray.std())
    brightness = float(gray.mean())
    min_side = min(h, w)

    penalties = 0.0
    if blur < cfg.blur_block:
        reasons.append(codes.reason("BLUR_HIGH", measured=round(blur, 1), threshold=cfg.blur_block))
        penalties += 45
    elif blur < cfg.blur_warn:
        reasons.append(codes.reason("BLUR_MODERATE", measured=round(blur, 1), threshold=cfg.blur_warn))
        penalties += 15

    if glare > cfg.glare_block:
        reasons.append(codes.reason("GLARE_HIGH", measured=round(glare, 4), threshold=cfg.glare_block))
        penalties += 40
    elif glare > cfg.glare_warn:
        reasons.append(codes.reason("GLARE_MODERATE", measured=round(glare, 4), threshold=cfg.glare_warn))
        penalties += 12

    abs_skew = abs(skew)
    if abs_skew > cfg.skew_block:
        reasons.append(codes.reason("SKEW_HIGH", measured=round(abs_skew, 1), threshold=cfg.skew_block))
        penalties += 35
    elif abs_skew > cfg.skew_warn:
        reasons.append(codes.reason("SKEW_MODERATE", measured=round(abs_skew, 1), threshold=cfg.skew_warn))
        penalties += 10

    if persp > cfg.perspective_warn:
        reasons.append(codes.reason("PERSPECTIVE_HIGH", measured=round(persp, 1), threshold=cfg.perspective_warn))
        penalties += 8

    if min_side < cfg.min_side_px:
        reasons.append(codes.reason("LOW_RESOLUTION", measured=min_side, threshold=cfg.min_side_px))
        penalties += 50
    elif min_side < cfg.warn_side_px:
        penalties += 5

    if contrast < cfg.contrast_warn:
        reasons.append(codes.reason("LOW_CONTRAST", measured=round(contrast, 1), threshold=cfg.contrast_warn))
        penalties += 10

    if brightness < cfg.brightness_warn_low:
        reasons.append(codes.reason(
            "DARK_IMAGE", measured=round(brightness, 1), threshold=cfg.brightness_warn_low))
        penalties += 10

    if quad is None:
        reasons.append(codes.reason("DOCUMENT_NOT_FOUND"))
        penalties += 6
    elif _touches_border(quad, (h, w)):
        reasons.append(codes.reason("DOCUMENT_CROPPED"))
        penalties += 5

    blocking = [r for r in reasons if r["severity"] == codes.BLOCK]
    status = "retake" if blocking else "ok"
    score = max(0.0, min(100.0, 100.0 - penalties))

    return {
        "status": status,
        "score": round(score, 1),
        "metrics": {
            "blur_laplacian_var": round(blur, 2),
            "glare_fraction": round(glare, 4),
            "skew_deg": round(skew, 2),
            "skew_method": skew_source,
            "perspective_deviation_deg": round(persp, 2),
            "contrast_std": round(contrast, 2),
            "brightness_mean": round(brightness, 2),
            "min_side_px": int(min_side),
            "document_found": quad is not None,
        },
        "quad": quad,
        "reasons": reasons,
    }
