"""Layout template matching against a cached template per document type.

A template is a reference page image plus the pixel boxes where each field
sits, both on a fixed canvas (default 1000x1414). Matching is classical:
illumination-flattened SSIM for overall layout, ink-projection correlation for
where the ink actually falls, and ORB keypoint overlap as a weak third signal.
No training, no model weights.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from . import codes
from .config import Config

REGISTRY_FILE = "index.json"


# --------------------------------------------------------------------------
# image helpers
# --------------------------------------------------------------------------
def flatten_illumination(gray: np.ndarray) -> np.ndarray:
    """Divide out slow lighting changes so SSIM compares ink, not shadows."""
    bg = cv2.GaussianBlur(gray, (0, 0), max(9, gray.shape[1] // 40))
    flat = cv2.divide(gray.astype(np.float32), bg.astype(np.float32) + 1e-3, scale=128.0)
    return np.clip(flat, 0, 255).astype(np.uint8)


def ssim(a: np.ndarray, b: np.ndarray) -> float:
    """Mean structural similarity of two same-size grayscale images."""
    a = a.astype(np.float64)
    b = b.astype(np.float64)
    c1 = (0.01 * 255) ** 2
    c2 = (0.03 * 255) ** 2
    k = (11, 11)
    sigma = 1.5
    mu_a = cv2.GaussianBlur(a, k, sigma)
    mu_b = cv2.GaussianBlur(b, k, sigma)
    mu_a2, mu_b2, mu_ab = mu_a * mu_a, mu_b * mu_b, mu_a * mu_b
    var_a = cv2.GaussianBlur(a * a, k, sigma) - mu_a2
    var_b = cv2.GaussianBlur(b * b, k, sigma) - mu_b2
    cov = cv2.GaussianBlur(a * b, k, sigma) - mu_ab
    num = (2 * mu_ab + c1) * (2 * cov + c2)
    den = (mu_a2 + mu_b2 + c1) * (var_a + var_b + c2)
    return float(np.mean(num / den))


def ink_profiles(gray: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
    """Row and column ink sums of a binarised page."""
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, bw = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    bw = (bw > 0).astype(np.float32)
    rows = bw.sum(axis=1)
    cols = bw.sum(axis=0)
    return rows, cols


def _resample_1d(p: np.ndarray, n: int = 512) -> np.ndarray:
    p = np.asarray(p, dtype=np.float64).ravel()
    if len(p) < 2:
        return np.zeros(n)
    x_old = np.linspace(0.0, 1.0, len(p))
    x_new = np.linspace(0.0, 1.0, n)
    return np.interp(x_new, x_old, p)


def _profile_corr(p1: np.ndarray, p2: np.ndarray) -> float:
    """Correlation of two ink projections, resampled to a common length."""
    a = _resample_1d(p1)
    b = _resample_1d(p2)
    if a.std() < 1e-6 or b.std() < 1e-6:
        return 0.0
    return float(np.corrcoef(a, b)[0, 1])


def _quad_is_frame(quad: np.ndarray, shape: Tuple[int, int]) -> bool:
    """True when the detected page edges are basically the image edges.

    Photos that already fill the frame must not be warped: mapping the border
    rectangle onto the canvas would scale and shift every field by a few
    percent, which is enough to spoil template matching.
    """
    h, w = shape
    area = float(cv2.contourArea(quad.astype(np.float32)))
    if area < 0.80 * float(h * w):
        return False
    corners = np.array([[0, 0], [w - 1, 0], [w - 1, h - 1], [0, h - 1]], dtype=np.float32)
    s_ = quad.sum(axis=1)
    d_ = np.diff(quad, axis=1).ravel()
    ordered = np.array([quad[np.argmin(s_)], quad[np.argmin(d_)],
                        quad[np.argmax(s_)], quad[np.argmax(d_)]], dtype=np.float32)
    return bool(np.max(np.linalg.norm(ordered - corners, axis=1)) < 0.06 * max(h, w))


def warp_to_canvas(bgr: np.ndarray, quad: Optional[np.ndarray],
                   canvas: Tuple[int, int]) -> Tuple[np.ndarray, str]:
    """Perspective-correct the page onto the template canvas. Returns (image, method)."""
    cw, ch = canvas
    if quad is not None and len(quad) == 4 and not _quad_is_frame(np.asarray(quad), bgr.shape[:2]):
        pts = np.array(quad, dtype=np.float32)
        s_ = pts.sum(axis=1)
        d_ = np.diff(pts, axis=1).ravel()
        src = np.zeros((4, 2), dtype=np.float32)
        src[0] = pts[np.argmin(s_)]
        src[2] = pts[np.argmax(s_)]
        src[1] = pts[np.argmin(d_)]
        src[3] = pts[np.argmax(d_)]
        dst = np.array([[0, 0], [cw - 1, 0], [cw - 1, ch - 1], [0, ch - 1]], dtype=np.float32)
        m = cv2.getPerspectiveTransform(src, dst)
        return cv2.warpPerspective(bgr, m, (cw, ch), flags=cv2.INTER_CUBIC), "perspective"
    return cv2.resize(bgr, (cw, ch), interpolation=cv2.INTER_AREA), "resize"


# --------------------------------------------------------------------------
# registry
# --------------------------------------------------------------------------
@dataclass
class Template:
    document_type: str
    directory: Path
    canvas: Tuple[int, int]
    fields: Dict[str, List[float]]
    seal: Optional[List[float]]
    synthetic: bool
    notes: str
    image: np.ndarray = field(repr=False, default=None)  # flattened grayscale
    rows: np.ndarray = field(repr=False, default=None)
    cols: np.ndarray = field(repr=False, default=None)


def _template_files(folder: Path) -> Tuple[Optional[Path], Optional[Path]]:
    """Find a folder's template pair, tolerating a name mangled by an upload.

    A file dropped in through the GitHub web UI arrives as "template (2).json".
    Both forms are accepted, and the plain name wins when both are present.
    """
    meta_path: Optional[Path] = folder / "template.json"
    img_path: Optional[Path] = folder / "template.png"
    if not meta_path.exists():
        found = sorted(folder.glob("template*.json"))
        meta_path = found[0] if found else None
    if not img_path.exists():
        found = sorted(folder.glob("template*.png"))
        img_path = found[0] if found else None
    return meta_path, img_path


def load_registry(template_dir: Path, problems: Optional[List[str]] = None) -> List[Template]:
    """Load every template the registry lists.

    A type that cannot be loaded is not dropped in silence: pass `problems` and
    each skipped entry is described there, because a missing template changes
    every verdict the pipeline gives for that document type.
    """
    index_path = Path(template_dir) / REGISTRY_FILE
    if not index_path.exists():
        if problems is not None:
            problems.append(f"no {REGISTRY_FILE} in {template_dir}")
        return []
    try:
        index = json.loads(index_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        if problems is not None:
            problems.append(f"{index_path} is not valid JSON")
        return []
    out: List[Template] = []
    loaded: Dict[str, str] = {}
    for entry in index.get("templates", []):
        name = entry.get("document_type", "")
        folder = Path(template_dir) / entry.get("path", name)
        meta_path, img_path = _template_files(folder)
        if meta_path is None or img_path is None:
            if problems is not None:
                problems.append(
                    f"{name or folder.name}: no template.json and template.png in {folder}"
                )
            continue
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            if problems is not None:
                problems.append(f"{meta_path} is not valid JSON")
            continue
        img = cv2.imread(str(img_path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            if problems is not None:
                problems.append(f"{img_path} could not be read as an image")
            continue
        canvas = tuple(meta.get("canvas") or [img.shape[1], img.shape[0]])
        if (img.shape[1], img.shape[0]) != tuple(canvas):
            img = cv2.resize(img, tuple(canvas), interpolation=cv2.INTER_AREA)
        flat = flatten_illumination(img)
        rows, cols = ink_profiles(flat)
        document_type = meta.get("document_type", name or folder.name)
        if document_type in loaded:
            # Two folders claiming one type: the second would silently win or lose.
            if problems is not None:
                problems.append(
                    f"{folder.name}: document_type {document_type!r} is already loaded from {loaded[document_type]}"
                )
            continue
        loaded[document_type] = folder.name
        out.append(Template(
            document_type=document_type,
            directory=folder,
            canvas=canvas,
            fields={k: list(v) for k, v in (meta.get("fields") or {}).items()},
            seal=meta.get("seal"),
            synthetic=bool(meta.get("synthetic", entry.get("synthetic", True))),
            notes=str(meta.get("notes", "")),
            image=flat,
            rows=rows,
            cols=cols,
        ))
    if problems is not None:
        for listed in index.get("templates", []):
            name = listed.get("document_type")
            if name and name not in loaded:
                problems.append(f"{name}: listed in {REGISTRY_FILE} but no template was loaded for it")
    return out
def _orb_overlap(a: np.ndarray, b: np.ndarray) -> float:
    orb = cv2.ORB_create(nfeatures=600)
    ka, da = orb.detectAndCompute(a, None)
    kb, db = orb.detectAndCompute(b, None)
    if da is None or db is None or len(ka) < 10 or len(kb) < 10:
        return 0.0
    bf = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=False)
    matches = bf.knnMatch(da, db, k=2)
    good = [m for pair in matches if len(pair) == 2 for m, n in [pair] if m.distance < 0.75 * n.distance]
    return float(len(good) / max(1, min(len(ka), len(kb))))


def score_against(warped_bgr: np.ndarray, tmpl: Template) -> dict:
    """Compare a canvas-aligned page against one template."""
    gray = cv2.cvtColor(warped_bgr, cv2.COLOR_BGR2GRAY)
    if (gray.shape[1], gray.shape[0]) != tmpl.canvas:
        gray = cv2.resize(gray, tmpl.canvas, interpolation=cv2.INTER_AREA)
    flat = flatten_illumination(gray)
    s = ssim(tmpl.image, flat)
    rows, cols = ink_profiles(flat)
    pr = _profile_corr(tmpl.rows, rows)
    pc = _profile_corr(tmpl.cols, cols)
    prof = float(np.clip((pr + pc) / 2.0, -1.0, 1.0))
    prof01 = (prof + 1.0) / 2.0
    orb = _orb_overlap(tmpl.image, flat)
    combined = 0.4 * s + 0.6 * prof01

    # vertical offset between the two ink profiles, as a share of page height
    n = min(len(tmpl.rows), len(rows))
    shift = 0.0
    if n > 32:
        a = tmpl.rows[:n] - tmpl.rows[:n].mean()
        b = rows[:n] - rows[:n].mean()
        best, best_shift = -1e18, 0
        for d in range(-int(n * 0.03), int(n * 0.03) + 1):
            if d >= 0:
                v = float(np.dot(a[: n - d], b[d:]))
            else:
                v = float(np.dot(a[-d:], b[: n + d]))
            if v > best:
                best, best_shift = v, d
        shift = best_shift / float(n)

    return {
        "document_type": tmpl.document_type,
        "ssim": round(s, 4),
        "profile_correlation": round(prof, 4),
        "orb_overlap": round(orb, 4),
        "score": round(float(combined), 4),
        "vertical_shift": round(shift, 4),
    }


def identify(warped_bgr: np.ndarray, templates: List[Template], cfg: Config) -> dict:
    """Pick the best template and decide how much to trust it."""
    result = {
        "document_type": None,
        "score": None,
        "status": "unknown",          # matched | low_similarity | unknown | insufficient_template
        "candidates": [],
        "template_synthetic": None,
        "template_notes": None,
        "vertical_shift": 0.0,
        "reasons": [],
    }
    if not templates:
        result["status"] = "insufficient_template"
        result["reasons"].append(codes.reason("TEMPLATE_MISSING"))
        return result

    scores = [score_against(warped_bgr, t) for t in templates]
    scores.sort(key=lambda s: s["score"], reverse=True)
    result["candidates"] = scores[:4]
    best = scores[0]
    result["document_type"] = best["document_type"]
    result["score"] = best["score"]
    result["vertical_shift"] = best["vertical_shift"]

    tmpl = next(t for t in templates if t.document_type == best["document_type"])
    result["template_synthetic"] = tmpl.synthetic
    result["template_notes"] = tmpl.notes
    result["fields"] = tmpl.fields
    result["seal"] = tmpl.seal
    result["canvas"] = list(tmpl.canvas)

    if best["score"] >= cfg.template_match:
        result["status"] = "matched"
        result["reasons"].append(codes.reason("TEMPLATE_MATCHED", measured=best["score"], threshold=cfg.template_match))
    elif best["score"] >= cfg.template_low:
        result["status"] = "low_similarity"
        result["reasons"].append(codes.reason(
            "TEMPLATE_LOW_SIMILARITY", measured=best["score"], threshold=cfg.template_match))
    else:
        result["status"] = "unknown"
        result["document_type"] = None
        result["fields"] = {}
        result["seal"] = None
        result["reasons"].append(codes.reason(
            "DOCUMENT_TYPE_UNKNOWN", measured=best["score"], threshold=cfg.template_low))
        return result

    if abs(best["vertical_shift"]) > 0.02:
        result["reasons"].append(codes.reason(
            "TEMPLATE_LAYOUT_SHIFT", measured=best["vertical_shift"], threshold=0.02))
    if tmpl.synthetic:
        result["reasons"].append(codes.reason("TEMPLATE_IS_SYNTHETIC"))
    return result
