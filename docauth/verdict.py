"""The verdict merge - the only place where scores become red / yellow / green.

Keeping this in one function is deliberate: the app needs one predictable rule
set, not four modules each making its own call.
"""
from __future__ import annotations

from typing import Dict, List, Optional

from . import codes
from .config import Config
from .fields import DOCUMENT_TYPES

SEVERITY_ORDER = {codes.BLOCK: 0, codes.WARN: 1, codes.INFO: 2}


def sort_reasons(reasons: List[dict]) -> List[dict]:
    return sorted(reasons, key=lambda r: (SEVERITY_ORDER.get(r["severity"], 3), r["check"], r["code"]))


def field_score(doc_type: Optional[str], field_result: dict) -> Optional[float]:
    """Share of this document type's fields that were found and look valid."""
    spec = DOCUMENT_TYPES.get(doc_type or "")
    if not spec:
        return None
    wanted = [f["key"] for f in spec["fields"]]
    if not wanted:
        return None
    got = 0.0
    for key in wanted:
        entry = field_result.get("fields", {}).get(key)
        if not entry or not entry.get("value"):
            continue
        got += 1.0 if entry.get("valid", True) else 0.5
    return got / len(wanted)


def merge(
    capture: dict,
    template_result: dict,
    ocr: dict,
    tamper_result: dict,
    field_result: dict,
    cfg: Config,
) -> dict:
    reasons: List[dict] = []
    reasons.extend(capture.get("reasons", []))
    reasons.extend(template_result.get("reasons", []))
    reasons.extend(ocr.get("reasons", []))
    reasons.extend(field_result.get("reasons", []))
    reasons.extend(tamper_result.get("reasons", []))

    # ---- the capture gate comes first and overrides everything ------------
    if capture.get("status") != "ok":
        # nothing else is reported: with a bad photo the other checks are noise,
        # and the app only needs the reason to ask for a retake
        return {
            "action": "retake",
            "verdict": None,
            "score": None,
            "components": {"capture": capture.get("score")},
            "reasons": sort_reasons(capture.get("reasons", [])),
            "summary": {
                "en": "Photo is not usable. Retake it before judging authenticity.",
                "hi": "तस्वीर इस्तेमाल लायक नहीं है। असली-नकली जाँचने से पहले दोबारा फ़ोटो लें।",
            },
        }

    layout = template_result.get("score")
    if template_result.get("status") not in ("matched", "low_similarity"):
        layout = None
    tamper = tamper_result.get("score")
    fields = field_score(template_result.get("document_type"), field_result)

    parts = [(layout, cfg.weight_layout), (tamper, cfg.weight_tamper), (fields, cfg.weight_fields)]
    used = [(v, w) for v, w in parts if v is not None]
    if not used:
        score = None
    else:
        score = sum(float(v) * w for v, w in used) / sum(w for _, w in used)

    sev = {r["severity"] for r in reasons}
    blocking = [r for r in reasons if r["severity"] == codes.BLOCK]
    warning = [r for r in reasons if r["severity"] == codes.WARN]

    if score is None:
        verdict = "yellow" if warning else "green"
    elif blocking:
        verdict = "red"
    elif score >= cfg.green_min and not warning:
        verdict = "green"
    elif score >= cfg.yellow_min:
        verdict = "yellow"
    else:
        verdict = "red"

    if verdict == "red" and score is not None and score < cfg.yellow_min:
        reasons.append(codes.reason("AUTHENTICITY_LOW_SCORE", measured=round(score, 3),
                                    threshold=cfg.yellow_min))
    if verdict == "green":
        reasons.append(codes.reason("ALL_CHECKS_PASSED"))

    action = "accept" if verdict == "green" else "review"
    summary = {
        "green": {
            "en": "No tampering signals found in the checks that could run.",
            "hi": "जो जाँचें हो सकीं, उनमें छेड़छाड़ का कोई संकेत नहीं मिला।",
        },
        "yellow": {
            "en": "Something needs a closer look before this document is accepted.",
            "hi": "इस दस्तावेज़ को मानने से पहले कुछ बातें जाँचनी ज़रूरी हैं।",
        },
        "red": {
            "en": "The checks found strong signs that this document was altered.",
            "hi": "जाँचों में दस्तावेज़ में बदलाव के मज़बूत संकेत मिले हैं।",
        },
    }[verdict]

    return {
        "action": action,
        "verdict": verdict,
        "score": None if score is None else round(float(score), 3),
        "components": {
            "layout": None if layout is None else round(float(layout), 3),
            "tamper": None if tamper is None else round(float(tamper), 3),
            "fields": None if fields is None else round(float(fields), 3),
        },
        "reasons": sort_reasons(reasons),
        "summary": summary,
    }
