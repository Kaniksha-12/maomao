"""Text reading with Tesseract, wrapped so a missing install degrades cleanly.

Why Tesseract: it is the only OCR engine that installs on a student's Windows
laptop without pulling a multi-gigabyte deep-learning stack, and its Hindi
model (`hin.traineddata`) is a small extra download. It runs fully offline.
Trade-off: accuracy on photos is well below a modern learned OCR, and the
Devanagari model is weaker than the Latin one.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import cv2
import numpy as np

from . import codes
from .config import Config

WINDOWS_CANDIDATES = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tesseract.exe"),
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "Tesseract-OCR", "tesseract.exe"),
]


def find_tesseract(explicit: Optional[str] = None) -> Optional[str]:
    """Locate the tesseract binary: explicit path, env var, PATH, then Windows defaults."""
    for cand in (explicit, os.environ.get("TESSERACT_CMD")):
        if cand and Path(cand).exists():
            return str(cand)
    found = shutil.which("tesseract")
    if found:
        return found
    for cand in WINDOWS_CANDIDATES:
        if cand and Path(cand).exists():
            return cand
    return None


def _run(cmd: List[str], timeout: int = 30) -> Optional[str]:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return (out.stdout or "") + (out.stderr or "")
    except Exception:
        return None


def engine_info(cmd: Optional[str]) -> dict:
    if not cmd:
        return {"available": False, "version": None, "languages": []}
    raw = _run([cmd, "--version"]) or ""
    first = raw.strip().splitlines()[0] if raw.strip() else ""
    langs_raw = _run([cmd, "--list-langs"]) or ""
    langs = [ln.strip() for ln in langs_raw.splitlines()[1:] if ln.strip() and " " not in ln.strip()]
    return {"available": True, "version": first or None, "languages": langs}


def _prepare(bgr: np.ndarray) -> Tuple[np.ndarray, float]:
    """Grayscale + contrast, upscaled for OCR. Returns (image, scale).

    The scale matters: word boxes come back in the upscaled frame and must be
    divided by it before they line up with template regions.
    """
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape[:2]
    long_side = max(h, w)
    scale = 1.0
    if long_side < 1600:
        scale = 1600.0 / long_side
        gray = cv2.resize(gray, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_CUBIC)
    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    return clahe.apply(gray), scale


def _pick_languages(info: dict, wanted: str) -> Tuple[str, List[str], List[str]]:
    requested = [p.strip() for p in re.split(r"[+,]", wanted) if p.strip()]
    have = set(info.get("languages") or [])
    use = [l for l in requested if l in have]
    missing = [l for l in requested if l not in have]
    if not use:
        use = ["eng"] if "eng" in have else (sorted(have)[:1] or [])
    return "+".join(use), use, missing


def read_text(bgr: np.ndarray, cfg: Config) -> dict:
    """Run OCR once. Returns text, word boxes and confidence, or an honest 'unavailable'."""
    cmd = find_tesseract(cfg.tesseract_cmd)
    info = engine_info(cmd)
    result = {
        "available": bool(info["available"]),
        "engine": "tesseract",
        "engine_version": info["version"],
        "requested_languages": [p for p in re.split(r"[+,]", cfg.lang) if p],
        "languages_used": [],
        "languages_missing": [],
        "text": "",
        "lines": [],
        "words": [],
        "mean_conf": None,
        "reasons": [],
    }
    if not info["available"]:
        result["reasons"].append(codes.reason("OCR_ENGINE_UNAVAILABLE"))
        return result

    try:
        import pytesseract
        from pytesseract import Output
    except Exception:
        result["available"] = False
        result["reasons"].append(codes.reason("OCR_ENGINE_UNAVAILABLE"))
        return result

    pytesseract.pytesseract.tesseract_cmd = cmd
    lang, used, missing = _pick_languages(info, cfg.lang)
    result["languages_used"] = used
    result["languages_missing"] = missing
    if "hin" in missing:
        result["reasons"].append(codes.reason("OCR_LANGUAGE_HINDI_UNAVAILABLE"))

    prepared, scale = _prepare(bgr)
    try:
        data = pytesseract.image_to_data(
            prepared, lang=lang or "eng", config="--oem 1 --psm 3",
            output_type=Output.DICT,
        )
    except Exception as exc:  # tesseract crashed or refused the language
        result["available"] = False
        result["error"] = str(exc)[:300]
        result["reasons"].append(codes.reason("OCR_ENGINE_UNAVAILABLE"))
        return result

    words: List[dict] = []
    n = len(data.get("text", []))
    for i in range(n):
        txt = (data["text"][i] or "").strip()
        if not txt:
            continue
        try:
            conf = float(data["conf"][i])
        except (TypeError, ValueError):
            conf = -1.0
        if conf < 0:
            continue
        words.append({
            "text": txt,
            "conf": round(conf, 1),
            "bbox": [int(round(data["left"][i] / scale)), int(round(data["top"][i] / scale)),
                     int(round(data["width"][i] / scale)), int(round(data["height"][i] / scale))],
            "line": (int(data["block_num"][i]), int(data["par_num"][i]), int(data["line_num"][i])),
        })

    # group words into lines in reading order
    grouped: Dict[tuple, List[dict]] = {}
    for wd in words:
        grouped.setdefault(wd["line"], []).append(wd)
    lines = []
    for key in sorted(grouped):
        ws = sorted(grouped[key], key=lambda w: w["bbox"][0])
        text = " ".join(w["text"] for w in ws)
        x0 = min(w["bbox"][0] for w in ws)
        y0 = min(w["bbox"][1] for w in ws)
        x1 = max(w["bbox"][0] + w["bbox"][2] for w in ws)
        y1 = max(w["bbox"][1] + w["bbox"][3] for w in ws)
        confs = [w["conf"] for w in ws if w["conf"] > 0]
        lines.append({
            "text": text,
            "bbox": [x0, y0, x1 - x0, y1 - y0],
            "conf": round(sum(confs) / len(confs), 1) if confs else 0.0,
        })

    confs = [w["conf"] for w in words if w["conf"] > 0]
    mean_conf = round(sum(confs) / len(confs), 1) if confs else None
    result.update({
        "scale": scale,
        "text": "\n".join(l["text"] for l in lines),
        "lines": lines,
        "words": words,
        "mean_conf": mean_conf,
    })
    if not words:
        result["reasons"].append(codes.reason("OCR_NO_TEXT"))
    elif mean_conf is not None and mean_conf < cfg.ocr_min_conf:
        result["reasons"].append(codes.reason("OCR_LOW_CONFIDENCE", measured=mean_conf, threshold=cfg.ocr_min_conf))
    return result
