"""Run the pipeline over the synthetic set and report precision and recall.

    python scripts/evaluate.py --dataset dataset --out reports/accuracy_synthetic.json

Read the output as: how well the checks do on *generated* documents. It says
nothing about real documents until someone runs the same harness on real
samples.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path
from typing import Dict, List

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from docauth.config import Config  # noqa: E402
from docauth.pipeline import check_document  # noqa: E402

# which reason codes count as "detected" for each tamper kind
KIND_CODES = {
    "name_edit": {"TAMPER_FIELD_OVERWRITE", "TAMPER_FONT_INCONSISTENT", "TAMPER_FONT_SIZE_INCONSISTENT"},
    "date_edit": {"TAMPER_FIELD_OVERWRITE", "TAMPER_FONT_INCONSISTENT", "TAMPER_DATE_ORDER"},
    "seal_copy": {"TAMPER_SEAL_DUPLICATE", "TAMPER_SEAL_MISALIGNED"},
    "digit_paste": {"TAMPER_DUPLICATE_DIGITS"},
    "region_recompress": {"TAMPER_ELA_HOTSPOT", "TAMPER_REGION_INCONSISTENT"},
}


def prf(tp: int, fp: int, fn: int) -> Dict[str, float]:
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    f1 = 2 * precision * recall / (precision + recall) if (precision + recall) else 0.0
    return {"tp": tp, "fp": fp, "fn": fn,
            "precision": round(precision, 3), "recall": round(recall, 3), "f1": round(f1, 3)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset", default=str(ROOT / "dataset"))
    ap.add_argument("--out", default=str(ROOT / "reports" / "accuracy_synthetic.json"))
    ap.add_argument("--quiet", action="store_true")
    ap.add_argument("--types", nargs="+", default=None, help="only these document types")
    args = ap.parse_args()

    dataset = Path(args.dataset)
    manifest = json.loads((dataset / "manifest.json").read_text(encoding="utf-8"))
    cfg = Config()

    rows: List[dict] = []
    cap_tp = cap_fp = cap_fn = cap_tn = 0
    tam_tp = tam_fp = tam_fn = tam_tn = 0
    action_ok = 0
    verdict_counts = defaultdict(int)
    kind_hits = defaultdict(lambda: [0, 0])   # kind -> [hit, total]
    missed = []

    entries = [e for e in manifest["images"]
               if not args.types or e["document_type"] in args.types]
    if not entries:
        ap.error("no images match the selection; the report was not written")
    for entry in entries:
        result = check_document(str(dataset / entry["file"]), cfg)
        codes_hit = {r["code"] for r in result["reasons"]}
        tamper_codes = {r["code"] for r in result["reasons"]
                        if r["check"] == "tamper" and r["severity"] in ("warn", "block")}
        predicted_retake = result["capture"]["status"] != "ok"
        gt_retake = not entry["capture_ok"]

        if gt_retake and predicted_retake:
            cap_tp += 1
        elif predicted_retake and not gt_retake:
            cap_fp += 1
        elif gt_retake and not predicted_retake:
            cap_fn += 1
        else:
            cap_tn += 1

        if entry["capture_ok"]:
            gt_tamper = bool(entry["tampered"])
            pred_tamper = bool(tamper_codes)
            if gt_tamper and pred_tamper:
                tam_tp += 1
            elif pred_tamper and not gt_tamper:
                tam_fp += 1
            elif gt_tamper and not pred_tamper:
                tam_fn += 1
            else:
                tam_tn += 1
            if gt_tamper and not pred_tamper:
                missed.append({"file": entry["file"], "kinds": entry["tamper_kinds"]})

        for kind in entry.get("tamper_kinds") or []:
            want = KIND_CODES.get(kind, set())
            kind_hits[kind][1] += 1
            if tamper_codes & want:
                kind_hits[kind][0] += 1

        if result["action"] == entry["expected_action"]:
            action_ok += 1
        verdict_counts[str(result["verdict"])] += 1

        rows.append({
            "file": entry["file"],
            "capture_ok": entry["capture_ok"],
            "tampered": entry["tampered"],
            "tamper_kinds": entry.get("tamper_kinds") or [],
            "variant": entry["variant"],
            "document_type": entry["document_type"],
            "expected_action": entry["expected_action"],
            "action": result["action"],
            "verdict": result["verdict"],
            "score": result["score"],
            "capture_status": result["capture"]["status"],
            "tamper_codes": sorted(tamper_codes),
            "all_codes": sorted(codes_hit),
        })
        if not args.quiet:
            print(f"{entry['file']:52s} exp={entry['expected_action']:6s} got={result['action']:6s} "
                  f"verdict={str(result['verdict']):6s} tamper={sorted(tamper_codes)}")

    report = {
        "dataset": str(dataset),
        "dataset_name": manifest.get("name"),
        "synthetic": True,
        "warning": ("All images are generated by scripts/generate_dataset.py. These numbers are "
                    "accuracy on synthetic data only and must not be quoted as real-world accuracy."),
        "images": len(rows),
        "capture_gate": prf(cap_tp, cap_fp, cap_fn),
        "tamper_detection": prf(tam_tp, tam_fp, tam_fn),
        "action_accuracy": round(action_ok / max(1, len(rows)), 3),
        "verdict_counts": dict(verdict_counts),
        "per_tamper_kind": {
            kind: {"hit": hit, "total": total, "recall": round(hit / total, 3) if total else None}
            for kind, (hit, total) in sorted(kind_hits.items())
        },
        "missed": missed,
        "per_image": rows,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("\n--- synthetic set ---")
    print(f"images           : {report['images']}")
    print(f"capture gate     : precision {report['capture_gate']['precision']} recall {report['capture_gate']['recall']}")
    print(f"tamper detection : precision {report['tamper_detection']['precision']} recall {report['tamper_detection']['recall']}")
    print(f"action accuracy  : {report['action_accuracy']}")
    for kind, stats in report["per_tamper_kind"].items():
        print(f"  {kind:20s} {stats['hit']}/{stats['total']}")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
