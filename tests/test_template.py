import json
import shutil

import cv2
import numpy as np

from docauth import quality, synth, template
from docauth.config import Config

CFG = Config()


def _bgr(doc_type):
    img, meta = synth.render_document(doc_type)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR), meta


def test_ssim_identity_and_difference():
    a = np.zeros((80, 80), dtype=np.uint8)
    a[20:60, 20:60] = 255
    b = a.copy()
    c = np.zeros((80, 80), dtype=np.uint8)
    c[10:30, 10:70] = 255
    assert template.ssim(a, b) > 0.99
    assert template.ssim(a, c) < 0.9


def test_registry_loads_synthetic_templates():
    problems = []
    templates = template.load_registry(CFG.template_dir, problems)
    assert {t.document_type for t in templates} >= {"land_record", "caste_certificate",
                                                    "ration_card", "income_proof"}
    assert all(t.synthetic for t in templates)
    assert problems == []


def test_every_document_type_the_generator_makes_has_a_template():
    problems = []
    templates = template.load_registry(CFG.template_dir, problems)
    assert {t.document_type for t in templates} == set(synth.SAMPLES)
    assert problems == []


def test_identify_picks_the_right_document_type():
    templates = template.load_registry(CFG.template_dir)
    for doc_type in sorted(synth.SAMPLES):
        bgr, _ = _bgr(doc_type)
        warped, _ = template.warp_to_canvas(bgr, None, CFG.canvas)
        res = template.identify(warped, templates, CFG)
        assert res["document_type"] == doc_type, res["candidates"]
        assert res["status"] == "matched"
        assert res["score"] >= CFG.template_match


def test_a_template_file_named_by_an_upload_still_loads(tmp_path):
    """GitHub's web upload names a second file "template (2).json"; that must not
    hide a document type from the registry."""
    source = CFG.template_dir / "land_record"
    folder = tmp_path / "land_record"
    folder.mkdir()
    shutil.copy(source / "template.json", folder / "template (2).json")
    shutil.copy(source / "template.png", folder / "template (2).png")
    (tmp_path / "index.json").write_text(
        json.dumps({"registry_version": 1, "templates": [
            {"document_type": "land_record", "path": "land_record", "synthetic": True}]}),
        encoding="utf-8",
    )
    problems = []
    templates = template.load_registry(tmp_path, problems)
    assert [t.document_type for t in templates] == ["land_record"]
    assert problems == []


def test_a_listed_type_with_no_template_files_is_reported(tmp_path):
    (tmp_path / "ration_card").mkdir()
    (tmp_path / "index.json").write_text(
        json.dumps({"registry_version": 1, "templates": [
            {"document_type": "ration_card", "path": "ration_card", "synthetic": True}]}),
        encoding="utf-8",
    )
    problems = []
    assert template.load_registry(tmp_path, problems) == []
    assert any("ration_card" in problem for problem in problems)


def test_two_folders_claiming_one_document_type_are_reported(tmp_path):
    source = CFG.template_dir / "land_record"
    for name in ("first", "second"):
        folder = tmp_path / name
        folder.mkdir()
        shutil.copy(source / "template.json", folder / "template.json")
        shutil.copy(source / "template.png", folder / "template.png")
    (tmp_path / "index.json").write_text(
        json.dumps({"registry_version": 1, "templates": [
            {"document_type": "land_record", "path": "first", "synthetic": True},
            {"document_type": "land_record", "path": "second", "synthetic": True}]}),
        encoding="utf-8",
    )
    problems = []
    templates = template.load_registry(tmp_path, problems)
    assert len(templates) == 1
    assert any("already loaded" in problem for problem in problems)


def test_warp_leaves_a_full_frame_photo_alone():
    bgr, _ = _bgr("land_record")
    cap = quality.analyse(bgr, CFG)
    _, method = template.warp_to_canvas(bgr, cap["quad"], CFG.canvas)
    assert method == "resize"


def test_missing_template_degrades_gracefully():
    bgr, _ = _bgr("land_record")
    warped, _ = template.warp_to_canvas(bgr, None, CFG.canvas)
    res = template.identify(warped, [], CFG)
    assert res["status"] == "insufficient_template"
    assert any(r["code"] == "TEMPLATE_MISSING" for r in res["reasons"])
