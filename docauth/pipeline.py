"""The whole check: one image in, one JSON object out.

Order matters and is fixed:
  quality gate -> perspective warp -> template match -> OCR -> fields -> tamper -> verdict
"""
from __future__ import annotations

import datetime as _dt
import hashlib
import os
import time
from pathlib import Path
from typing import Optional

import cv2

from . import CONTRACT_VERSION, __version__, codes, fields, ocr, quality, tamper, template, verdict
from .config import Config

DEFAULT_CFG = Config()


def _sha256(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _empty_result(path: str, message_code: str, started: float, cfg: Config) -> dict:
    reason = codes.reason(message_code)
    return {
        "contract_version": CONTRACT_VERSION,
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "input": {"path": str(path), "sha256": None, "width": None, "height": None},
        "document_type": None,
        "document_type_label": None,
        "action": "retake",
        "verdict": None,
        "score": None,
        "capture": {"status": "retake", "score": 0.0, "metrics": {}, "reasons": [reason]},
        "checks": {"template": None, "ocr": None, "tamper": None, "fields": None},
        "fields": {},
        "reasons": [reason],
        "summary": {
            "en": "The image could not be read.",
            "hi": "तस्वीर पढ़ी नहीं जा सकी।",
        },
        "meta": {
            "pipeline_version": __version__,
            "elapsed_ms": int((time.time() - started) * 1000),
            "offline": True,
            "config": cfg.to_dict(),
        },
    }


def check_document(image_path: str, cfg: Optional[Config] = None) -> dict:
    cfg = cfg or DEFAULT_CFG
    started = time.time()
    path = str(image_path)
    bgr = cv2.imread(path, cv2.IMREAD_COLOR)
    if bgr is None:
        return _empty_result(path, "IMAGE_UNREADABLE", started, cfg)

    debug_dir = str(cfg.debug_dir) if cfg.debug_dir else None
    if debug_dir:
        os.makedirs(debug_dir, exist_ok=True)

    # 1. capture gate ------------------------------------------------------
    capture = quality.analyse(bgr, cfg)
    quad = capture.pop("quad", None)
    if debug_dir:
        dbg = bgr.copy()
        lines = [
            "blur=%.1f  glare=%.4f  skew=%.1f  persp=%.1f" % (
                capture["metrics"]["blur_laplacian_var"], capture["metrics"]["glare_fraction"],
                capture["metrics"]["skew_deg"], capture["metrics"]["perspective_deviation_deg"]),
            "contrast=%.1f  brightness=%.1f  min_side=%d" % (
                capture["metrics"]["contrast_std"], capture["metrics"]["brightness_mean"],
                capture["metrics"]["min_side_px"]),
            "capture status: %s (score %.1f)" % (capture["status"], capture["score"]),
        ]
        for i, text in enumerate(lines):
            cv2.putText(dbg, text, (12, 30 + i * 28), cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 0, 255), 2)
        if quad is not None:
            cv2.polylines(dbg, [quad.astype(int)], True, (0, 255, 0), 3)
        cv2.imwrite(os.path.join(debug_dir, "01_quality.png"), dbg)

    # 2. align to the template canvas -------------------------------------
    warped, warp_method = template.warp_to_canvas(bgr, quad, cfg.canvas)
    if debug_dir:
        cv2.imwrite(os.path.join(debug_dir, "02_warped.png"), warped)

    # 3. which document is this? ------------------------------------------
    registry_problems: list[str] = []
    templates = template.load_registry(cfg.template_dir, registry_problems)
    tpl = template.identify(warped, templates, cfg)
    doc_type = tpl.get("document_type")
    regions = tpl.get("fields") or {}
    seal_region = tpl.get("seal")

    # 4. read the text -----------------------------------------------------
    ocr_res = ocr.read_text(warped, cfg)

    # 5. fields ------------------------------------------------------------
    field_res = fields.extract_fields(doc_type, ocr_res, regions)

    # 6. tamper ------------------------------------------------------------
    field_texts = {k: (v.get("value") or "") for k, v in field_res.get("fields", {}).items()}
    tamper_res = tamper.analyse(warped, ocr_res, regions, field_res.get("dates", {}),
                                seal_region, cfg, debug_dir, field_texts)

    # 7. verdict -----------------------------------------------------------
    v = verdict.merge(capture, tpl, ocr_res, tamper_res, field_res, cfg)

    label = fields.DOCUMENT_TYPE_LABELS.get(doc_type) if doc_type else None
    result = {
        "contract_version": CONTRACT_VERSION,
        "generated_at": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "input": {
            "path": path,
            "sha256": _sha256(path),
            "width": int(bgr.shape[1]),
            "height": int(bgr.shape[0]),
        },
        "document_type": doc_type,
        "document_type_label": label,
        "action": v["action"],
        "verdict": v["verdict"],
        "score": v["score"],
        "capture": {
            "status": capture["status"],
            "score": capture["score"],
            "metrics": capture["metrics"],
            "reasons": capture["reasons"],
        },
        "checks": {
            "template": {
                "status": tpl.get("status"),
                "document_type": doc_type,
                "score": tpl.get("score"),
                "candidates": tpl.get("candidates"),
                "synthetic": tpl.get("template_synthetic"),
                "template_notes": tpl.get("template_notes"),
                "vertical_shift": tpl.get("vertical_shift"),
                "warp": warp_method,
            },
            "ocr": {
                "available": ocr_res.get("available"),
                "engine": ocr_res.get("engine"),
                "engine_version": ocr_res.get("engine_version"),
                "languages_used": ocr_res.get("languages_used"),
                "languages_missing": ocr_res.get("languages_missing"),
                "mean_conf": ocr_res.get("mean_conf"),
                "word_count": len(ocr_res.get("words") or []),
                "text": ocr_res.get("text"),
            },
            "tamper": {
                "score": tamper_res.get("score"),
                "checks": tamper_res.get("checks"),
            },
            "fields": {
                "score": v["components"].get("fields"),
                "found": sum(1 for f in field_res.get("fields", {}).values() if f.get("value")),
                "expected": len(field_res.get("fields", {})),
            },
        },
        "fields": field_res.get("fields", {}),
        "verdict_components": v["components"],
        "reasons": v["reasons"],
        "summary": v["summary"],
        "meta": {
            "pipeline_version": __version__,
            "elapsed_ms": int((time.time() - started) * 1000),
            "offline": True,
            "weights": {
                "layout": cfg.weight_layout,
                "tamper": cfg.weight_tamper,
                "fields": cfg.weight_fields,
            },
            "thresholds": {
                "green_min": cfg.green_min,
                "yellow_min": cfg.yellow_min,
                "template_match": cfg.template_match,
                "blur_block": cfg.blur_block,
                "glare_block": cfg.glare_block,
                "skew_block": cfg.skew_block,
            },
            "template_dir": str(cfg.template_dir),
            "template_problems": registry_problems,
        },
    }
    return result
