"""Field extraction: pull name, dates, ID numbers and authority out of the text.

Two strategies, used together:
  * region-guided  - if the matched template says where a field sits, take the
    words inside that box. This is the accurate one, and it survives OCR
    reading the page in an odd order.
  * label-guided   - regex on "<label> : <value>" from the full text. Fallback
    when there is no template or the box is empty.
Nothing here is a learned model: it is regex plus document-type knowledge.
"""
from __future__ import annotations

import datetime as _dt
import re

from . import codes
from typing import Dict, List, Optional, Tuple

DATE_FORMATS = [
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y",
    "%Y-%m-%d", "%d %b %Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y",
]

DOCUMENT_TYPES: Dict[str, dict] = {
    "land_record": {
        "label": {"en": "Land record (Record of Rights)", "hi": "भूमि अभिलेख (अधिकार अभिलेख)"},
        "fields": [
            {"key": "owner_name", "kind": "text",
             "label": {"en": "Owner name", "hi": "भूमि स्वामी का नाम"},
             "labels": ["owner name", "name of owner", "khatedar", "भूमि स्वामी", "नाम"]},
            {"key": "father_name", "kind": "text",
             "label": {"en": "Father's name", "hi": "पिता का नाम"},
             "labels": ["father", "father's name", "पिता का नाम"]},
            {"key": "village", "kind": "text",
             "label": {"en": "Village", "hi": "गाँव"},
             "labels": ["village", "गाँव"]},
            {"key": "plot_no", "kind": "id",
             "label": {"en": "Plot / khasra no.", "hi": "खसरा / प्लॉट संख्या"},
             "labels": ["khasra", "plot no", "plot number", "survey no", "खसरा"]},
            {"key": "area", "kind": "text",
             "label": {"en": "Area", "hi": "क्षेत्रफल"},
             "labels": ["area", "क्षेत्रफल"]},
            {"key": "record_no", "kind": "id",
             "label": {"en": "Record no.", "hi": "अभिलेख संख्या"},
             "labels": ["record no", "record number", "अभिलेख संख्या"]},
            {"key": "date_of_issue", "kind": "date",
             "label": {"en": "Date of issue", "hi": "जारी होने की तारीख़"},
             "labels": ["date of issue", "issued on", "issue date", "जारी तिथि"]},
            {"key": "issuing_authority", "kind": "text",
             "label": {"en": "Issuing authority", "hi": "जारीकर्ता अधिकारी"},
             "labels": ["issued by", "issuing authority", "tehsildar", "जारीकर्ता"]},
        ],
    },
    "caste_certificate": {
        "label": {"en": "Caste certificate", "hi": "जाति प्रमाण पत्र"},
        "fields": [
            {"key": "name", "kind": "text",
             "label": {"en": "Name", "hi": "नाम"},
             "labels": ["name", "नाम"]},
            {"key": "father_name", "kind": "text",
             "label": {"en": "Father's name", "hi": "पिता का नाम"},
             "labels": ["father", "पिता का नाम"]},
            {"key": "caste", "kind": "text",
             "label": {"en": "Caste", "hi": "जाति"},
             "labels": ["caste", "जाति"]},
            {"key": "certificate_no", "kind": "id",
             "label": {"en": "Certificate no.", "hi": "प्रमाण पत्र संख्या"},
             "labels": ["certificate no", "certificate number", "प्रमाण पत्र संख्या"]},
            {"key": "date_of_issue", "kind": "date",
             "label": {"en": "Date of issue", "hi": "जारी होने की तारीख़"},
             "labels": ["date of issue", "issued on", "जारी तिथि"]},
            {"key": "issuing_authority", "kind": "text",
             "label": {"en": "Issuing authority", "hi": "जारीकर्ता अधिकारी"},
             "labels": ["issued by", "issuing authority", "जारीकर्ता"]},
        ],
    },
    "ration_card": {
        "label": {"en": "Ration card", "hi": "राशन कार्ड"},
        "fields": [
            {"key": "head_of_family", "kind": "text",
             "label": {"en": "Head of family", "hi": "परिवार का मुखिया"},
             "labels": ["head of family", "name", "परिवार का मुखिया"]},
            {"key": "card_no", "kind": "id",
             "label": {"en": "Card no.", "hi": "कार्ड संख्या"},
             "labels": ["card no", "ration card no", "कार्ड संख्या"]},
            {"key": "category", "kind": "text",
             "label": {"en": "Category", "hi": "श्रेणी"},
             "labels": ["category", "श्रेणी"]},
            {"key": "village", "kind": "text",
             "label": {"en": "Village / address", "hi": "गाँव / पता"},
             "labels": ["village", "address", "गाँव"]},
            {"key": "member_count", "kind": "id",
             "label": {"en": "Members", "hi": "सदस्य संख्या"},
             "labels": ["members", "family members", "सदस्य"]},
            {"key": "date_of_issue", "kind": "date",
             "label": {"en": "Date of issue", "hi": "जारी होने की तारीख़"},
             "labels": ["date of issue", "issued on", "जारी तिथि"]},
            {"key": "issuing_authority", "kind": "text",
             "label": {"en": "Issuing authority", "hi": "जारीकर्ता अधिकारी"},
             "labels": ["issued by", "issuing authority", "जारीकर्ता"]},
        ],
    },
    "income_proof": {
        "label": {"en": "Income proof", "hi": "आय प्रमाण"},
        "fields": [
            {"key": "name", "kind": "text",
             "label": {"en": "Name", "hi": "नाम"},
             "labels": ["name", "नाम"]},
            {"key": "annual_income", "kind": "text",
             "label": {"en": "Annual income", "hi": "वार्षिक आय"},
             "labels": ["annual income", "income", "वार्षिक आय"]},
            {"key": "certificate_no", "kind": "id",
             "label": {"en": "Certificate no.", "hi": "प्रमाण पत्र संख्या"},
             "labels": ["certificate no", "certificate number", "प्रमाण पत्र संख्या"]},
            {"key": "date_of_issue", "kind": "date",
             "label": {"en": "Date of issue", "hi": "जारी होने की तारीख़"},
             "labels": ["date of issue", "issued on", "जारी तिथि"]},
            {"key": "valid_until", "kind": "date",
             "label": {"en": "Valid until", "hi": "मान्य तिथि तक"},
             "labels": ["valid until", "valid up to", "मान्य तक"]},
            {"key": "issuing_authority", "kind": "text",
             "label": {"en": "Issuing authority", "hi": "जारीकर्ता अधिकारी"},
             "labels": ["issued by", "issuing authority", "जारीकर्ता"]},
        ],
    },
}

DOCUMENT_TYPE_LABELS = {k: v["label"] for k, v in DOCUMENT_TYPES.items()}


def parse_date(text: str) -> Optional[_dt.date]:
    cleaned = re.sub(r"[^0-9A-Za-z,./ -]", " ", text or "")
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    candidates = [cleaned]
    m = re.search(r"(\d{1,2}[/.-]\d{1,2}[/.-]\d{2,4})", cleaned)
    if m:
        candidates.insert(0, m.group(1))
    m = re.search(r"(\d{1,2}\s+[A-Za-z]{3,9},?\s+\d{4})", cleaned)
    if m:
        candidates.insert(0, m.group(1))
    for cand in candidates:
        for fmt in DATE_FORMATS:
            try:
                return _dt.datetime.strptime(cand.strip().replace(",", ""), fmt).date()
            except ValueError:
                continue
    return None


def _words_in_box(ocr: dict, box: Tuple[float, float, float, float]) -> List[dict]:
    """Words whose centre falls inside box (pixel coords)."""
    x0, y0, x1, y1 = box
    out = []
    for w in ocr.get("words", []):
        bx, by, bw, bh = w["bbox"]
        cx, cy = bx + bw / 2.0, by + bh / 2.0
        if x0 <= cx <= x1 and y0 <= cy <= y1:
            out.append(w)
    return out


def _from_region(ocr: dict, box: Optional[Tuple[float, float, float, float]]) -> Tuple[str, float]:
    if not box:
        return "", 0.0
    ws = _words_in_box(ocr, box)
    if not ws:
        return "", 0.0
    ws.sort(key=lambda w: (round(w["bbox"][1] / 12.0), w["bbox"][0]))
    text = " ".join(w["text"] for w in ws).strip()
    confs = [w["conf"] for w in ws if w["conf"] > 0]
    return text, (sum(confs) / len(confs) if confs else 0.0)


def _from_labels(ocr: dict, labels: List[str]) -> Tuple[str, float]:
    for line in ocr.get("lines", []):
        low = line["text"].lower()
        for lab in labels:
            if lab.lower() in low:
                idx = low.index(lab.lower()) + len(lab)
                rest = line["text"][idx:]
                rest = re.sub(r"^[\s:.\-–]+", "", rest).strip()
                if len(rest) >= 2:
                    return rest, float(line.get("conf") or 0.0)
    return "", 0.0


def extract_fields(doc_type: Optional[str], ocr: dict, regions: Optional[Dict[str, list]] = None) -> dict:
    """Return {field_key: {value, confidence, source, bbox, label, parsed}} plus reasons."""
    spec = DOCUMENT_TYPES.get(doc_type or "")
    out: dict = {"fields": {}, "dates": {}, "reasons": []}
    if not spec:
        return out

    for f in spec["fields"]:
        key = f["key"]
        region = None
        if regions and key in regions:
            region = tuple(regions[key])
        value, conf = _from_region(ocr, region)
        source = "region" if value else ""
        if not value:
            value, conf = _from_labels(ocr, f["labels"])
            source = "label" if value else "none"

        entry = {
            "value": value or None,
            "confidence": round(float(conf), 1) if value else None,
            "source": source or "none",
            "label": f["label"],
        }
        if region:
            entry["region"] = [round(float(v), 1) for v in region]

        if f["kind"] == "date":
            parsed = parse_date(value) if value else None
            entry["parsed"] = parsed.isoformat() if parsed else None
            if parsed:
                out["dates"][key] = parsed
            elif value:
                out["reasons"].append(codes.reason("FIELD_INVALID_FORMAT", field=key))
                entry["valid"] = False
            elif ocr.get("available"):
                out["reasons"].append(codes.reason("FIELD_NOT_FOUND", field=key))
        elif f["kind"] == "id":
            ok = bool(re.search(r"\d{3,}", value or ""))
            entry["valid"] = ok
            if value and not ok:
                out["reasons"].append(codes.reason("FIELD_INVALID_FORMAT", field=key))
            elif not value and ocr.get("available"):
                out["reasons"].append(codes.reason("FIELD_NOT_FOUND", field=key))
        else:
            ok = len((value or "").strip()) >= 3
            entry["valid"] = ok
            if value and not ok:
                out["reasons"].append(codes.reason("FIELD_INVALID_FORMAT", field=key))
            elif not value and ocr.get("available"):
                out["reasons"].append(codes.reason("FIELD_NOT_FOUND", field=key))

        out["fields"][key] = entry

    return out
