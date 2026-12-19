"""Build the template registry from generated samples.

Run:  python scripts/build_templates.py
Writes templates/<document_type>/{template.png,template.json} and templates/index.json.
Every template is synthetic. Drop a real sample into the same folder (and a
template.json next to it) to replace it for field use.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from docauth import synth  # noqa: E402


def main() -> int:
    tpl_root = ROOT / "templates"
    tpl_root.mkdir(parents=True, exist_ok=True)
    entries = []
    for doc_type in synth.SAMPLES:
        img, meta = synth.render_document(doc_type, seed=7)
        folder = tpl_root / doc_type
        folder.mkdir(parents=True, exist_ok=True)
        img.save(folder / "template.png")
        template = {
            "document_type": doc_type,
            "synthetic": True,
            "canvas": meta["canvas"],
            "fields": meta["fields"],
            "seal": meta["seal"],
            "notes": ("Built from a generated sample by scripts/build_templates.py. "
                      "Not a real document. Replace with a real sample before field use."),
        }
        (folder / "template.json").write_text(
            json.dumps(template, ensure_ascii=False, indent=2), encoding="utf-8")
        entries.append({"document_type": doc_type, "path": doc_type, "synthetic": True})
        print(f"built template: {doc_type}")
    index = {
        "registry_version": 1,
        "note": "All templates here are synthetic. Add real ones with synthetic=false.",
        "templates": entries,
    }
    (tpl_root / "index.json").write_text(json.dumps(index, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"wrote {tpl_root / 'index.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
