"""Synthetic document renderer.

Everything here draws a *fake* document: no real person's data, no real
government emblem, and a footer that says so. Its job is to give the pipeline
layouts and edits to test against, not to pass as a real record. Any accuracy
number produced from these images is an accuracy number on synthetic data.
"""
from __future__ import annotations

import math
import random
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from PIL import Image, ImageDraw, ImageFilter, ImageFont

CANVAS = (1000, 1414)
PAPER = (246, 244, 238)
INK = (28, 30, 38)
INK_LIGHT = (90, 92, 100)
SEAL_INK = (96, 68, 148)
BORDER = (40, 42, 60)

_FONT_CANDIDATES = {
    "sans": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "C:/Windows/Fonts/arial.ttf",
             "C:/Windows/Fonts/segoeui.ttf"],
    "sans_bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", "C:/Windows/Fonts/arialbd.ttf",
                  "C:/Windows/Fonts/segoeuib.ttf"],
    "serif": ["/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf", "C:/Windows/Fonts/times.ttf",
              "C:/Windows/Fonts/georgia.ttf"],
    "serif_bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf", "C:/Windows/Fonts/timesbd.ttf"],
    "mono": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf", "C:/Windows/Fonts/consola.ttf"],
    "hindi": ["/usr/share/fonts/truetype/noto/NotoSansDevanagari-Regular.ttf", "C:/Windows/Fonts/Nirmala.ttf",
              "C:/Windows/Fonts/mangal.ttf"],
}


def font(name: str, size: int):
    for path in _FONT_CANDIDATES.get(name, []):
        if Path(path).exists():
            try:
                return ImageFont.truetype(path, size)
            except OSError:
                continue
    return ImageFont.load_default()


def hindi_available() -> bool:
    return any(Path(p).exists() for p in _FONT_CANDIDATES["hindi"])


SAMPLES: Dict[str, dict] = {
    "land_record": {
        "owner_name": "Ramesh Shankar Patil",
        "father_name": "Shankar Vitthal Patil",
        "village": "Khed, Pune",
        "plot_no": "142/2",
        "area": "1.45 hectare",
        "record_no": "RR-2026-00913",
        "date_of_issue": "14/03/2026",
        "issuing_authority": "Tehsildar, Khed",
    },
    "caste_certificate": {
        "name": "Sunita Mohan Devi",
        "father_name": "Mohan Lal Devi",
        "caste": "Other Backward Class",
        "certificate_no": "MH/2025/004512",
        "date_of_issue": "02/07/2025",
        "issuing_authority": "Sub Divisional Magistrate, Khed",
    },
    "ration_card": {
        "head_of_family": "Lakshmi Bai Kulkarni",
        "card_no": "2334 5567 8891",
        "category": "BPL",
        "village": "Khed, Pune",
        "member_count": "5",
        "date_of_issue": "11/01/2025",
        "issuing_authority": "Food and Civil Supplies Officer",
    },
    "income_proof": {
        "name": "Arjun Kumar Yadav",
        "annual_income": "Rs. 96000 per year",
        "certificate_no": "INC/2026/00771",
        "date_of_issue": "05/02/2026",
        "valid_until": "04/02/2027",
        "issuing_authority": "Tehsildar, Khed",
    },
}

FIELD_LABELS = {
    "land_record": [
        ("owner_name", "Owner name"), ("father_name", "Father's name"), ("village", "Village"),
        ("plot_no", "Khasra / plot no."), ("area", "Area"), ("record_no", "Record no."),
        ("date_of_issue", "Date of issue"), ("issuing_authority", "Issued by"),
    ],
    "caste_certificate": [
        ("name", "Name"), ("father_name", "Father's name"), ("caste", "Caste"),
        ("certificate_no", "Certificate no."), ("date_of_issue", "Date of issue"),
        ("issuing_authority", "Issued by"),
    ],
    "ration_card": [
        ("head_of_family", "Head of family"), ("card_no", "Card no."), ("category", "Category"),
        ("village", "Village"), ("member_count", "Members"), ("date_of_issue", "Date of issue"),
        ("issuing_authority", "Issued by"),
    ],
    "income_proof": [
        ("name", "Name"), ("annual_income", "Annual income"), ("certificate_no", "Certificate no."),
        ("date_of_issue", "Date of issue"), ("valid_until", "Valid until"),
        ("issuing_authority", "Issued by"),
    ],
}

HEADERS = {
    "land_record": ("GOVERNMENT OF MAHARASHTRA", "RECORD OF RIGHTS (7/12 EXTRACT)",
                    "Office of the Tehsildar, Khed - Form VII", "भूमि अभिलेख"),
    "caste_certificate": ("GOVERNMENT OF MAHARASHTRA", "CASTE CERTIFICATE",
                          "Issued under the Maharashtra Scheduled Castes Rules", "जाति प्रमाण पत्र"),
    "ration_card": ("DEPARTMENT OF FOOD AND CIVIL SUPPLIES", "RATION CARD",
                    "Public Distribution System - Family Card", "राशन कार्ड"),
    "income_proof": ("GOVERNMENT OF MAHARASHTRA", "INCOME CERTIFICATE",
                     "Office of the Tehsildar, Khed", "आय प्रमाण"),
}


def _paper(seed: int = 0) -> Image.Image:
    rng = random.Random(seed)
    img = Image.new("RGB", CANVAS, PAPER)
    px = img.load()
    w, h = CANVAS
    for _ in range(w * h // 26):
        x, y = rng.randrange(w), rng.randrange(h)
        r, g, b = px[x, y]
        dv = rng.randint(-7, 7)
        px[x, y] = (max(0, min(255, r + dv)), max(0, min(255, g + dv)), max(0, min(255, b + dv)))
    return img.filter(ImageFilter.GaussianBlur(0.4))


def draw_seal(img: Image.Image, center: Tuple[int, int], r: int, lines: List[str]) -> List[int]:
    layer = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    cx, cy = center
    col = SEAL_INK + (215,)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=col, width=4)
    d.ellipse([cx - r + 9, cy - r + 9, cx + r - 9, cy + r - 9], outline=col, width=2)
    f = font("sans_bold", max(12, r // 4))
    for i, line in enumerate(lines):
        tw = d.textlength(line, font=f)
        d.text((cx - tw / 2, cy - (len(lines) * (r // 3)) / 2 + i * (r // 3)), line, font=f, fill=col)
    for k in range(12):
        ang = k * 30
        x0 = cx + math.cos(math.radians(ang)) * (r - 14)
        y0 = cy + math.sin(math.radians(ang)) * (r - 14)
        x1 = cx + math.cos(math.radians(ang)) * (r - 5)
        y1 = cy + math.sin(math.radians(ang)) * (r - 5)
        d.line([x0, y0, x1, y1], fill=col, width=2)
    rotated = layer.rotate(-11, center=center, resample=Image.BICUBIC)
    img.paste(Image.alpha_composite(img.convert("RGBA"), rotated).convert("RGB"), (0, 0))
    return [cx - r, cy - r, cx + r, cy + r]


def render_document(doc_type: str, values: Optional[dict] = None, seed: int = 7,
                    with_hindi: bool = True) -> Tuple[Image.Image, dict]:
    """Draw one synthetic document. Returns the image and where each field sits."""
    if doc_type not in SAMPLES:
        raise ValueError(f"unknown document type: {doc_type}")
    vals = dict(SAMPLES[doc_type])
    vals.update(values or {})
    img = _paper(seed)
    d = ImageDraw.Draw(img)
    W, H = CANVAS

    d.rectangle([36, 36, W - 36, H - 36], outline=BORDER, width=3)
    d.rectangle([46, 46, W - 46, H - 46], outline=BORDER, width=1)

    state, title, sub, hi_title = HEADERS[doc_type]
    f_state = font("sans", 17)
    f_title = font("sans_bold", 33)
    f_sub = font("sans", 15)
    tw = d.textlength(state, font=f_state)
    d.text(((W - tw) / 2, 74), state, font=f_state, fill=INK_LIGHT)
    tw = d.textlength(title, font=f_title)
    d.text(((W - tw) / 2, 104), title, font=f_title, fill=INK)
    tw = d.textlength(sub, font=f_sub)
    d.text(((W - tw) / 2, 150), sub, font=f_sub, fill=INK_LIGHT)
    d.line([80, 186, W - 80, 186], fill=INK, width=2)
    if with_hindi and hindi_available():
        f_hi = font("hindi", 16)
        tw = d.textlength(hi_title, font=f_hi)
        d.text(((W - tw) / 2, 196), hi_title, font=f_hi, fill=INK_LIGHT)

    regions: Dict[str, List[int]] = {}
    rows = FIELD_LABELS[doc_type]
    has_photo = doc_type in ("caste_certificate", "ration_card")
    left = 92
    value_x = 400
    value_right = 700 if has_photo else W - 110
    y = 300
    step = 56
    f_label = font("sans", 18)
    f_value = font("sans", 20)

    if has_photo:
        d.rectangle([720, 268, 892, 484], outline=INK_LIGHT, width=2)
        f_ph = font("sans", 13)
        tw = d.textlength("PHOTO", font=f_ph)
        d.text((720 + (172 - tw) / 2, 366), "PHOTO", font=f_ph, fill=INK_LIGHT)

    for key, label in rows:
        d.text((left, y), label, font=f_label, fill=INK_LIGHT)
        d.text((left + d.textlength(label, font=f_label) + 10, y), ":", font=f_label, fill=INK_LIGHT)
        d.text((value_x, y - 2), str(vals.get(key, "")), font=f_value, fill=INK)
        regions[key] = [value_x - 6, y - 6, value_right, y + 30]
        lx = left + d.textlength(label, font=f_label) + 22
        while lx < value_x - 10:
            d.line([lx, y + 22, lx + 2, y + 22], fill=(190, 190, 195))
            lx += 7
        y += step

    seal_box = draw_seal(img, (782, 1150), 86, ["TEHSILDAR", "KHED", "OFFICE"])
    d = ImageDraw.Draw(img)
    d.line([110, 1178, 360, 1178], fill=INK, width=2)
    f_sig = font("sans", 14)
    d.text((118, 1186), "Authorised Signatory", font=f_sig, fill=INK_LIGHT)
    d.text((118, 1208), str(vals.get("issuing_authority", "")), font=f_sig, fill=INK_LIGHT)

    f_foot = font("sans", 10)
    foot = "SYNTHETIC SAMPLE - NOT A REAL DOCUMENT - generated for testing"
    tw = d.textlength(foot, font=f_foot)
    d.text(((W - tw) / 2, H - 72), foot, font=f_foot, fill=(150, 150, 155))
    d.text((W - 150, H - 72), "Page 1 of 1", font=f_foot, fill=(150, 150, 155))

    return img, {"fields": regions, "seal": seal_box, "canvas": list(CANVAS)}


def save_jpeg(img: Image.Image, path: Path, quality: int = 90) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(path, "JPEG", quality=quality)
