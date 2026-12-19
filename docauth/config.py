"""Thresholds and paths, in one place.

Every number here was picked by hand against the synthetic set in
`scripts/generate_dataset.py`. They are starting points, not calibrated
values: real documents under real phone cameras will need these re-tuned.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Dict, Optional

PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_TEMPLATE_DIR = PACKAGE_DIR.parent / "templates"


@dataclass
class Config:
    # where template folders live
    template_dir: Path = DEFAULT_TEMPLATE_DIR
    # OCR
    tesseract_cmd: Optional[str] = None   # None -> auto-detect
    lang: str = "eng+hin"                 # falls back to eng if hin is missing
    ocr_min_conf: float = 45.0            # below this, words are dropped
    # capture gate (measured on a 1200 px long side, see quality.py)
    min_side_px: int = 700                # below this: retake
    warn_side_px: int = 1000
    blur_block: float = 40.0              # Laplacian variance
    blur_warn: float = 110.0
    glare_block: float = 0.045            # fraction of clipped pixels
    glare_warn: float = 0.018
    skew_block: float = 8.0               # degrees
    skew_warn: float = 3.0
    perspective_warn: float = 9.0         # degrees off square
    contrast_warn: float = 30.0           # gray std-dev
    brightness_warn_low: float = 105.0    # gray mean
    brightness_warn_high: float = 232.0
    # template matching
    template_match: float = 0.78          # >= this: matched
    template_low: float = 0.60            # >= this: right family, poor match
    # tamper heuristics
    ela_block: int = 24                   # block size for ELA / texture checks
    ela_hotspot_ratio: float = 2.6        # block energy vs page median
    ela_hotspot_min_area: int = 2         # consecutive hot blocks needed
    font_size_tolerance: float = 0.28     # within-field size spread
    font_field_deviation: float = 0.35    # field stroke size vs the page's other fields
    seal_duplicate_ssim: float = 0.86
    overwrite_bright: int = 246
    # verdict merge
    weight_layout: float = 0.30
    weight_tamper: float = 0.45
    weight_fields: float = 0.25
    green_min: float = 0.78
    yellow_min: float = 0.45
    # misc
    canvas: tuple = (1000, 1414)          # template canvas (w, h)
    debug_dir: Optional[Path] = None
    extra: Dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["template_dir"] = str(self.template_dir)
        d["debug_dir"] = str(self.debug_dir) if self.debug_dir else None
        return d
