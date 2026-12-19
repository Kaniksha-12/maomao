"""Tamper heuristics.

Every check here is a classical signal, and every one of them is noisy. They
are combined, never used alone, and each carries `"source": "heuristic"` in the
JSON so nobody mistakes them for a trained detector. A red verdict needs a
blocking rule (contradictory dates) or several warnings together.
"""
from __future__ import annotations

import datetime as _dt
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from . import codes
from .config import Config
from .template import ssim


# --------------------------------------------------------------------------
# error level analysis
# --------------------------------------------------------------------------
def ela_map(bgr: np.ndarray, quality: int = 75) -> np.ndarray:
    ok, buf = cv2.imencode(".jpg", bgr, [int(cv2.IMWRITE_JPEG_QUALITY), quality])
    if not ok:
        return np.zeros(bgr.shape[:2], dtype=np.float32)
    recompressed = cv2.imdecode(buf, cv2.IMREAD_COLOR)
    diff = cv2.absdiff(bgr.astype(np.int16), recompressed.astype(np.int16)).astype(np.float32)
    return diff.max(axis=2)


def ela_check(bgr: np.ndarray, cfg: Config) -> dict:
    """Blocks that re-compress differently from other blocks of the same kind.

    Error level analysis on its own flags every glyph edge on a text page. So
    blocks are split into text blocks and paper blocks first, and each block is
    compared only with blocks of its own kind. A pasted or re-saved patch then
    stands out from its peers instead of from the page average.
    """
    e = ela_map(bgr)
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, bw = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    ink = (bw > 0).astype(np.float32)
    h, w = e.shape
    bs = cfg.ela_block
    gh, gw = h // bs, w // bs
    if gh < 6 or gw < 6:
        return {"score": 1.0, "hotspot_ratio": 0.0, "hotspots": [], "reasons": []}
    blocks = e[: gh * bs, : gw * bs].reshape(gh, bs, gw, bs).mean(axis=(1, 3)).astype(np.float32)
    ink_frac = ink[: gh * bs, : gw * bs].reshape(gh, bs, gw, bs).mean(axis=(1, 3))

    text_mask = (ink_frac > 0.03) & (ink_frac < 0.7)
    paper_mask = ink_frac <= 0.03
    hot = np.zeros_like(blocks, dtype=bool)
    stats = {}
    for name, mask in (("text", text_mask), ("paper", paper_mask)):
        vals = blocks[mask]
        if vals.size < 30:
            continue
        med = float(np.median(vals))
        mad = float(np.median(np.abs(vals - med))) or 0.2
        threshold = med + 5.0 * mad
        hot |= mask & (blocks > threshold) & (blocks > max(1.0, med * 1.6))
        stats[name] = {"blocks": int(vals.size), "median": round(med, 2), "mad": round(mad, 2)}

    ratio = float(hot.sum()) / float(hot.size)
    hotspots: List[List[int]] = []
    if hot.any():
        n, labels, stat, _ = cv2.connectedComponentsWithStats(hot.astype(np.uint8), connectivity=8)
        for i in range(1, n):
            if stat[i, cv2.CC_STAT_AREA] >= cfg.ela_hotspot_min_area:
                hotspots.append([
                    int(stat[i, cv2.CC_STAT_LEFT] * bs), int(stat[i, cv2.CC_STAT_TOP] * bs),
                    int(stat[i, cv2.CC_STAT_WIDTH] * bs), int(stat[i, cv2.CC_STAT_HEIGHT] * bs),
                ])
    reasons: List[dict] = []
    score = 1.0
    # threshold set high on purpose: on the synthetic set the ratio does not
    # separate edited pages from clean ones, so ELA is reported as a number and
    # only a very strong, localised hotspot raises a warning
    if ratio > 0.20 and hotspots:
        reasons.append(codes.reason("TAMPER_ELA_HOTSPOT", measured=round(ratio, 4), threshold=0.20))
        score -= min(0.25, 0.10 + ratio)
    return {
        "score": round(max(0.0, score), 4),
        "hotspot_ratio": round(ratio, 4),
        "hotspots": hotspots[:8],
        "page_ela_median": round(float(np.median(blocks)), 2),
        "block_stats": stats,
        "reasons": reasons,
    }


# --------------------------------------------------------------------------
# local texture / noise consistency
# --------------------------------------------------------------------------
def texture_check(bgr: np.ndarray, cfg: Config) -> dict:
    """Noise level of flat paper areas, block by block.

    Edited regions are usually re-compressed or resampled, which changes the
    noise floor of the paper inside them. Comparing only the flat (low-gradient)
    blocks avoids flagging text itself as noise.
    """
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY).astype(np.float32)
    lap = np.abs(cv2.Laplacian(gray, cv2.CV_32F))
    bs = cfg.ela_block
    h, w = lap.shape
    gh, gw = h // bs, w // bs
    if gh < 4 or gw < 4:
        return {"score": 1.0, "outlier_ratio": 0.0, "reasons": []}
    blocks = lap[: gh * bs, : gw * bs].reshape(gh, bs, gw, bs).mean(axis=(1, 3)).ravel()
    band = blocks[blocks <= np.percentile(blocks, 60)]  # paper, not text
    flat = band[band <= np.percentile(band, 50)]
    if len(flat) < 8 or float(np.median(flat)) <= 0.0:
        return {"score": 1.0, "outlier_ratio": 0.0, "reasons": [], "note": "no flat areas"}
    med = float(np.median(flat))
    mad = float(np.median(np.abs(flat - med))) or 0.1
    hot = band > med + 8.0 * mad
    ratio = float(hot.sum()) / float(len(band))
    reasons: List[dict] = []
    score = 1.0
    if ratio > 0.10:
        reasons.append(codes.reason("TAMPER_REGION_INCONSISTENT", measured=round(ratio, 4), threshold=0.10))
        score -= min(0.15, 0.06 + ratio)
    return {"score": round(max(0.0, score), 4), "outlier_ratio": round(ratio, 4),
            "paper_noise": round(med, 2), "reasons": reasons}


# --------------------------------------------------------------------------
# text metrics per field: size and stroke weight
# --------------------------------------------------------------------------
def _components(bgr: np.ndarray) -> List[dict]:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    blur = cv2.GaussianBlur(gray, (3, 3), 0)
    _, bw = cv2.threshold(blur, 0, 255, cv2.THRESH_BINARY_INV + cv2.THRESH_OTSU)
    n, labels, stats, cents = cv2.connectedComponentsWithStats(bw, connectivity=8)
    comps: List[dict] = []
    dist = cv2.distanceTransform(bw, cv2.DIST_L2, 3)
    for i in range(1, n):
        x, y, w, h, area = (int(stats[i, cv2.CC_STAT_LEFT]), int(stats[i, cv2.CC_STAT_TOP]),
                            int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT]),
                            int(stats[i, cv2.CC_STAT_AREA]))
        if area < 8 or h < 4 or h > 90 or w > 200:
            continue
        if h / max(1.0, w) > 6.0:
            continue
        mask = labels[y:y + h, x:x + w] == i
        thickness = float(dist[y:y + h, x:x + w][mask].max() * 2.0)
        comps.append({
            "bbox": [x, y, w, h], "area": area, "height": h,
            "thickness": thickness, "cx": x + w / 2.0, "cy": y + h / 2.0,
        })
    return comps


def font_check(bgr: np.ndarray, field_regions: Dict[str, List[float]], cfg: Config) -> dict:
    """Compare character height and stroke weight inside each field with the page."""
    comps = _components(bgr)
    reasons: List[dict] = []
    score = 1.0
    detail: Dict[str, dict] = {}
    if len(comps) < 25:
        return {"score": 1.0, "fields": detail, "reasons": [], "note": "too little text"}

    page_h = float(np.median([c["height"] for c in comps]))
    page_t = float(np.median([c["thickness"] for c in comps]))

    # reference: the typical field on this page, not the whole page (headers and
    # labels are set in other sizes and would bias the comparison)
    field_stats = []
    for box in (field_regions or {}).values():
        x0, y0, x1, y1 = box
        inside = [c for c in comps if x0 <= c["cx"] <= x1 and y0 <= c["cy"] <= y1]
        if len(inside) >= 3:
            field_stats.append((float(np.median([c["height"] for c in inside])),
                                float(np.median([c["thickness"] for c in inside]))))
    if len(field_stats) >= 3:
        ref_h = float(np.median([f[0] for f in field_stats]))
        ref_t = float(np.median([f[1] for f in field_stats]))
    else:
        ref_h, ref_t = page_h, page_t

    for key, box in (field_regions or {}).items():
        x0, y0, x1, y1 = box
        inside = [c for c in comps if x0 <= c["cx"] <= x1 and y0 <= c["cy"] <= y1]
        if len(inside) < 3:
            continue
        heights = np.array([c["height"] for c in inside], dtype=np.float32)
        thick = np.array([c["thickness"] for c in inside], dtype=np.float32)
        med_h = float(np.median(heights))
        med_t = float(np.median(thick))
        spread = float(heights.std() / max(1.0, med_h))
        h_ratio = med_h / ref_h if ref_h else 1.0
        t_ratio = med_t / ref_t if ref_t else 1.0
        detail[key] = {
            "chars": len(inside), "height": round(med_h, 1), "height_ratio": round(h_ratio, 3),
            "thickness": round(med_t, 2), "thickness_ratio": round(t_ratio, 3),
            "size_spread": round(spread, 3),
        }
        dev = max(abs(h_ratio - 1.0), abs(t_ratio - 1.0))
        if dev > cfg.font_field_deviation:
            reasons.append(codes.reason(
                "TAMPER_FONT_INCONSISTENT", field=key, measured=round(dev, 3),
                threshold=cfg.font_field_deviation))
            score -= 0.20
        if spread > cfg.font_size_tolerance:
            reasons.append(codes.reason(
                "TAMPER_FONT_SIZE_INCONSISTENT", field=key, measured=round(spread, 3),
                threshold=cfg.font_size_tolerance))
            score -= 0.12
    return {"score": round(max(0.0, score), 4), "fields": detail,
            "page_height": round(page_h, 1), "page_thickness": round(page_t, 2),
            "reference_height": round(ref_h, 1), "reference_thickness": round(ref_t, 2),
            "reasons": reasons}


# --------------------------------------------------------------------------
# digit spacing inside numeric fields
# --------------------------------------------------------------------------
def duplicate_digits_check(field_texts: Dict[str, str]) -> dict:
    """A number field that repeats the same 3+ digit group twice.

    Pixel-level copy-move was tried first and dropped: a JPEG re-encode puts the
    pasted copy on a different 8x8 block phase, so the pixels are never equal
    (measured: no identical window in any test image). What survives is the
    result of the paste: a number with a repeated group, like 202026.
    """
    reasons: List[dict] = []
    score = 1.0
    flagged: List[dict] = []
    for key, text in (field_texts or {}).items():
        digits = "".join(ch for ch in (text or "") if ch.isdigit())
        if len(digits) < 6:
            continue
        seen = {}
        hit = None
        for i in range(len(digits) - 2):
            tri = digits[i:i + 3]
            if tri in seen:
                hit = {"group": tri, "positions": [seen[tri], i]}
                break
            seen[tri] = i
        if hit:
            reasons.append(codes.reason("TAMPER_DUPLICATE_DIGITS", field=key,
                                        measured=hit["group"]))
            flagged.append({"field": key, "text": text, **hit})
            score -= 0.20
    return {"score": round(max(0.0, score), 4), "flagged": flagged, "reasons": reasons}


# --------------------------------------------------------------------------
# seals
# --------------------------------------------------------------------------
def seal_candidates(bgr: np.ndarray) -> List[dict]:
    """Stamp-like ink blobs: saturated blue/purple or red marks, roughly round.

    Colour is the strongest cheap cue for a rubber stamp. A stamp in plain
    black ink will not be found this way, which is a documented limitation.
    """
    hsv = cv2.cvtColor(bgr, cv2.COLOR_BGR2HSV)
    h, s, v = hsv[..., 0], hsv[..., 1], hsv[..., 2]
    blue_purple = (s >= 55) & (v >= 40) & (h >= 100) & (h <= 175)
    red = (s >= 80) & (v >= 40) & ((h <= 10) | (h >= 170))
    mask = (blue_purple | red).astype(np.uint8) * 255
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, np.ones((9, 9), np.uint8), iterations=2)
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    out: List[dict] = []
    for i in range(1, n):
        x, y, w, hh = (int(stats[i, cv2.CC_STAT_LEFT]), int(stats[i, cv2.CC_STAT_TOP]),
                       int(stats[i, cv2.CC_STAT_WIDTH]), int(stats[i, cv2.CC_STAT_HEIGHT]))
        area = int(stats[i, cv2.CC_STAT_AREA])
        if area < 1500 or w < 40 or hh < 40:
            continue
        aspect = w / float(hh)
        if not (0.6 <= aspect <= 1.7):
            continue
        if w > 0.35 * bgr.shape[1] or hh > 0.35 * bgr.shape[0]:
            continue      # a page border, not a stamp
        if area / float(w * hh) < 0.04:
            continue      # thin outline, not an ink stamp
        out.append({"box": [x, y, w, hh], "center": [x + w // 2, y + hh // 2], "area": area})
    out.sort(key=lambda d: d["area"], reverse=True)
    return out[:6]


def seal_check(bgr: np.ndarray, expected_region: Optional[List[float]], cfg: Config) -> dict:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    reasons: List[dict] = []
    score = 1.0
    found = seal_candidates(bgr)
    patches = []
    for f in found:
        x, y, w, hh = f["box"]
        patches.append(cv2.resize(gray[y:y + hh, x:x + w], (64, 64), interpolation=cv2.INTER_AREA))

    duplicate = None
    for i in range(len(patches)):
        for j in range(i + 1, len(patches)):
            sim = ssim(patches[i], patches[j])
            if sim >= cfg.seal_duplicate_ssim:
                duplicate = {"pair": [found[i]["center"], found[j]["center"]], "ssim": round(sim, 3)}
                break
        if duplicate:
            break
    if duplicate:
        reasons.append(codes.reason("TAMPER_SEAL_DUPLICATE", measured=duplicate["ssim"],
                                    threshold=cfg.seal_duplicate_ssim))
        score -= 0.20

    if expected_region and found:
        ex0, ey0, ex1, ey1 = expected_region
        inside = [f for f in found if ex0 <= f["center"][0] <= ex1 and ey0 <= f["center"][1] <= ey1]
        if not inside:
            reasons.append(codes.reason("TAMPER_SEAL_MISALIGNED"))
            score -= 0.08

    return {
        "score": round(max(0.0, score), 4),
        "seals_found": len(found),
        "seal_boxes": [f["box"] for f in found],
        "duplicate": duplicate,
        "reasons": reasons,
    }


# --------------------------------------------------------------------------
# overwritten / painted-over field
# --------------------------------------------------------------------------
def overwrite_check(bgr: np.ndarray, field_regions: Dict[str, List[float]], cfg: Config) -> dict:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    paper = float(np.median(gray))
    reasons: List[dict] = []
    flagged: List[dict] = []
    if paper >= 245:  # page already clipped white; the check cannot tell white-out from paper
        return {"score": 1.0, "flagged": [], "reasons": [], "note": "page clipped white"}
    level = max(paper + 10.0, float(cfg.overwrite_bright))
    for key, box in (field_regions or {}).items():
        x0, y0, x1, y1 = [int(round(v)) for v in box]
        crop = gray[y0:y1, x0:x1]
        if crop.size < 400:
            continue
        mask = (crop >= level).astype(np.uint8)
        if mask.mean() < 0.02:
            continue
        n, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        for i in range(1, n):
            area = int(stats[i, cv2.CC_STAT_AREA])
            w = int(stats[i, cv2.CC_STAT_WIDTH])
            h = int(stats[i, cv2.CC_STAT_HEIGHT])
            if area < 0.01 * crop.size:
                continue
            if w < 20 or h < 8:
                continue
            flagged.append({"field": key, "area": area, "box": [x0 + int(stats[i, cv2.CC_STAT_LEFT]),
                                                               y0 + int(stats[i, cv2.CC_STAT_TOP]), w, h]})
            break
    score = 1.0
    if flagged:
        reasons.append(codes.reason("TAMPER_FIELD_OVERWRITE", field=flagged[0]["field"]))
        score -= 0.18
    return {"score": round(max(0.0, score), 4), "flagged": flagged,
            "paper_level": round(paper, 1), "reasons": reasons}


# --------------------------------------------------------------------------
# date rules
# --------------------------------------------------------------------------
def date_check(dates: Dict[str, _dt.date], today: Optional[_dt.date] = None) -> dict:
    reasons: List[dict] = []
    score = 1.0
    today = today or _dt.date.today()
    issue = dates.get("date_of_issue")
    valid = dates.get("valid_until")
    if issue and valid and issue > valid:
        reasons.append(codes.reason(
            "TAMPER_DATE_ORDER", measured=f"{issue.isoformat()} > {valid.isoformat()}"))
        score -= 0.40
    if issue and issue > today + _dt.timedelta(days=1):
        reasons.append(codes.reason("TAMPER_DATE_FUTURE", measured=issue.isoformat()))
        score -= 0.12
    if valid and issue and (valid - issue).days > 365 * 25:
        reasons.append(codes.reason(
            "TAMPER_DATE_ORDER", measured=f"{(valid - issue).days} days"))
        score -= 0.20
    return {"score": round(max(0.0, score), 4), "reasons": reasons}


# --------------------------------------------------------------------------
# entry point
# --------------------------------------------------------------------------
def analyse(bgr: np.ndarray, ocr: dict, field_regions: Dict[str, List[float]],
            dates: Dict[str, _dt.date], seal_region: Optional[List[float]],
            cfg: Config, debug_dir: Optional[str] = None,
            field_texts: Optional[Dict[str, str]] = None) -> dict:
    checks = {
        "ela": ela_check(bgr, cfg),
        "texture": texture_check(bgr, cfg),
        "font": font_check(bgr, field_regions, cfg),
        "duplicate_digits": duplicate_digits_check(field_texts or {}),
        "seal": seal_check(bgr, seal_region, cfg),
        "overwrite": overwrite_check(bgr, field_regions, cfg),
        "dates": date_check(dates),
    }
    reasons: List[dict] = []
    for name, res in checks.items():
        reasons.extend(res.get("reasons", []))

    # combine: the weakest check dominates, but only up to a point
    weights = {"ela": 0.10, "texture": 0.10, "font": 0.25, "duplicate_digits": 0.15,
               "seal": 0.20, "overwrite": 0.10, "dates": 0.30}
    total_w = sum(weights.values())
    score = sum(checks[k]["score"] * w for k, w in weights.items()) / total_w

    # if the same edit shows up in two independent checks, pull the score down
    codes_hit = {r["code"] for r in reasons if r["severity"] in (codes.WARN, codes.BLOCK)}
    if len(codes_hit) >= 2:
        score *= 0.88
    if any(r["severity"] == codes.BLOCK for r in reasons):
        score = min(score, 0.35)

    if debug_dir:
        import os
        os.makedirs(debug_dir, exist_ok=True)
        heat = ela_map(bgr)
        heat_n = cv2.normalize(heat, None, 0, 255, cv2.NORM_MINMAX).astype(np.uint8)
        cv2.imwrite(os.path.join(debug_dir, "03_ela_heatmap.png"), cv2.applyColorMap(heat_n, cv2.COLORMAP_JET))
        overlay = bgr.copy()
        for box in checks["ela"]["hotspots"]:
            x, y, w, h = box
            cv2.rectangle(overlay, (x, y), (x + w, y + h), (0, 0, 255), 2)
        for f in checks["overwrite"]["flagged"]:
            x, y, w, h = f["box"]
            cv2.rectangle(overlay, (x, y), (x + w, y + h), (255, 0, 255), 2)
        for f in checks["seal"]["seal_boxes"]:
            x, y, w, h = f
            cv2.circle(overlay, (x + w // 2, y + h // 2), w // 2, (255, 128, 0), 2)
        cv2.imwrite(os.path.join(debug_dir, "04_tamper_overlay.png"), overlay)

    return {
        "score": round(float(np.clip(score, 0.0, 1.0)), 4),
        "checks": {k: {kk: vv for kk, vv in v.items() if kk != "reasons"} for k, v in checks.items()},
        "reasons": reasons,
    }
