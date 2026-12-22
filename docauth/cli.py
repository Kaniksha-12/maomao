"""Command line entry point.

    python -m docauth check photo.jpg --pretty
    python -m docauth templates
    python -m docauth version
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import CONTRACT_VERSION, __version__
from .config import Config
from .pipeline import check_document
from .template import load_registry


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="docauth", description="Offline document authenticity checks.")
    sub = p.add_subparsers(dest="command")

    c = sub.add_parser("check", help="check one document photo and print the JSON result")
    c.add_argument("image", help="path to the photo")
    c.add_argument("--template-dir", default=None, help="folder holding the template registry")
    c.add_argument("--tesseract-cmd", default=None, help="full path to tesseract.exe if it is not on PATH")
    c.add_argument("--lang", default=None, help="OCR languages, e.g. eng+hin")
    c.add_argument("--out", default=None, help="also write the JSON to this file")
    c.add_argument("--debug-dir", default=None, help="write annotated debug images here")
    c.add_argument("--pretty", action="store_true", help="indent the JSON")
    c.add_argument("--quiet", action="store_true", help="print nothing; use with --out")

    t = sub.add_parser("templates", help="list installed templates")
    t.add_argument("--template-dir", default=None)
    t.add_argument("--json", action="store_true")

    sub.add_parser("version", help="print versions")
    return p


def main(argv=None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.command == "check":
        if args.quiet and not args.out:
            parser.error("check --quiet requires --out so the verdict is saved")
        if args.out:
            image_path = Path(args.image)
            output_path = Path(args.out)
            same_path = image_path.resolve() == output_path.resolve()
            if not same_path and image_path.exists() and output_path.exists():
                same_path = image_path.samefile(output_path)
            if same_path:
                parser.error("check --out must not overwrite the input image")
    if args.command in (None, "version"):
        print(f"docauth {__version__} (contract {CONTRACT_VERSION})")
        return 0

    if args.command == "templates":
        cfg = Config()
        if args.template_dir:
            cfg.template_dir = Path(args.template_dir)
        problems: list[str] = []
        tpls = load_registry(cfg.template_dir, problems)
        for problem in problems:
            print(f"warning: {problem}", file=sys.stderr)
        if args.json:
            print(json.dumps([{
                "document_type": t.document_type,
                "synthetic": t.synthetic,
                "canvas": list(t.canvas),
                "fields": sorted(t.fields),
                "notes": t.notes,
            } for t in tpls], ensure_ascii=False, indent=2))
        else:
            if not tpls:
                print(f"no templates found in {cfg.template_dir}")
            for t in tpls:
                print(f"{t.document_type:20s} synthetic={str(t.synthetic):5s} "
                      f"fields={len(t.fields):2d} canvas={t.canvas[0]}x{t.canvas[1]}")
        return 0

    cfg = Config()
    if args.template_dir:
        cfg.template_dir = Path(args.template_dir)
    if args.tesseract_cmd:
        cfg.tesseract_cmd = args.tesseract_cmd
    if args.lang:
        cfg.lang = args.lang
    if args.debug_dir:
        cfg.debug_dir = Path(args.debug_dir)

    result = check_document(args.image, cfg)
    text = json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    if not args.quiet:
        print(text)
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
