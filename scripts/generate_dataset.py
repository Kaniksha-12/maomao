"""Generate the synthetic evaluation set.

    python scripts/generate_dataset.py --out dataset

Every image is generated, so nothing here is private data and nothing here
proves real-world accuracy. The manifest records the ground truth for each
file so scripts/evaluate.py can score the pipeline against it.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Callable, Dict, List, Tuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from docauth import mutations as M  # noqa: E402
from docauth import synth  # noqa: E402

# variant name -> (ground truth, how to build it)
VARIANT_DOC = "synthetic document authenticity check - test set v1"


def build_variants(doc_type: str) -> List[Tuple[str, Callable, dict]]:
    """Return (variant, builder, ground truth) for one document type."""
    _, meta = synth.render_document(doc_type)
    regions = meta["fields"]
    seal = meta["seal"]
    first_key = synth.FIELD_LABELS[doc_type][0][0]
    id_key = next((k for k in ("record_no", "certificate_no", "card_no") if k in regions), first_key)
    date_key = "date_of_issue"

    def base(**values):
        img, m = synth.render_document(doc_type, values=values or None)
        return M.jpeg_roundtrip(img)

    def v_clean():
        return base()

    def v_blur():
        return M.blur(base(), 2.6)

    def v_glare():
        return M.glare(base())

    def v_skew():
        return M.skew(base(), 9.0)

    def v_lowres():
        return M.low_resolution(base(), 420)

    def v_dark():
        return M.darken(base(), 0.4)

    def v_name():
        return M.change_name(base(), regions[first_key])

    def v_date():
        old = synth.SAMPLES[doc_type].get(date_key, "14/03/2026")
        year = old.split("/")[-1]
        new = old.replace(year, "2019") if year in old else "14/03/2019"
        return M.alter_date(base(), regions[date_key], old, new)

    def v_seal():
        return M.paste_seal(base(), seal, (200, 930))

    def v_digits():
        return M.copy_move_digits(base(), regions[id_key])

    def v_patch():
        return M.edit_patch(base(), regions[first_key])

    clean_gt = {"capture_ok": True, "tampered": False, "tamper_kinds": [], "expected_action": "accept"}
    return [
        ("clean", v_clean, clean_gt),
        ("blur", v_blur, {"capture_ok": False, "tampered": False, "tamper_kinds": [], "expected_action": "retake"}),
        ("glare", v_glare, {"capture_ok": False, "tampered": False, "tamper_kinds": [], "expected_action": "retake"}),
        ("skew", v_skew, {"capture_ok": False, "tampered": False, "tamper_kinds": [], "expected_action": "retake"}),
        ("lowres", v_lowres, {"capture_ok": False, "tampered": False, "tamper_kinds": [], "expected_action": "retake"}),
        ("dark", v_dark, {"capture_ok": False, "tampered": False, "tamper_kinds": [], "expected_action": "retake"}),
        ("tamper_name", v_name, {"capture_ok": True, "tampered": True, "tamper_kinds": ["name_edit"],
                                 "expected_action": "review"}),
        ("tamper_date", v_date, {"capture_ok": True, "tampered": True, "tamper_kinds": ["date_edit"],
                                 "expected_action": "review"}),
        ("tamper_seal", v_seal, {"capture_ok": True, "tampered": True, "tamper_kinds": ["seal_copy"],
                                 "expected_action": "review"}),
        ("tamper_digits", v_digits, {"capture_ok": True, "tampered": True, "tamper_kinds": ["digit_paste"],
                                     "expected_action": "review"}),
        ("tamper_patch", v_patch, {"capture_ok": True, "tampered": True, "tamper_kinds": ["region_recompress"],
                                   "expected_action": "review"}),
    ]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dataset"))
    ap.add_argument("--types", nargs="+", choices=sorted(synth.SAMPLES), default=list(synth.SAMPLES))
    ap.add_argument("--variants", nargs="+", default=None,
                    help="subset of variants, e.g. clean blur tamper_name")
    args = ap.parse_args()

    if args.variants:
        valid = {name for name, _, _ in build_variants(args.types[0])}
        unknown = sorted(set(args.variants) - valid)
        if unknown:
            ap.error(f"unknown variant(s): {', '.join(unknown)}; choose from {', '.join(sorted(valid))}")

    out = Path(args.out)
    entries: List[dict] = []
    for doc_type in args.types:
        folder = out / doc_type
        folder.mkdir(parents=True, exist_ok=True)
        for variant, builder, gt in build_variants(doc_type):
            if args.variants and variant not in args.variants:
                continue
            img = builder()
            path = folder / f"{doc_type}_{variant}.jpg"
            synth.save_jpeg(img, path, quality=90)
            entries.append({
                "file": str(path.relative_to(out)).replace("\\", "/"),
                "document_type": doc_type,
                "variant": variant,
                "synthetic": True,
                **gt,
            })
            print(f"wrote {path}")

    manifest = {
        "name": VARIANT_DOC,
        "synthetic": True,
        "note": ("Every image is generated by scripts/generate_dataset.py. Accuracy measured "
                 "on this set is accuracy on synthetic data, not on real documents."),
        "count": len(entries),
        "images": entries,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {out / 'manifest.json'} ({len(entries)} images)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
