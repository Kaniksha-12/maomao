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
    templates = template.load_registry(CFG.template_dir)
    assert {t.document_type for t in templates} >= {"land_record", "caste_certificate",
                                                    "ration_card", "income_proof"}
    assert all(t.synthetic for t in templates)


def test_identify_picks_the_right_document_type():
    templates = template.load_registry(CFG.template_dir)
    for doc_type in ("land_record", "ration_card"):
        bgr, _ = _bgr(doc_type)
        warped, _ = template.warp_to_canvas(bgr, None, CFG.canvas)
        res = template.identify(warped, templates, CFG)
        assert res["document_type"] == doc_type, res["candidates"]
        assert res["status"] == "matched"
        assert res["score"] >= CFG.template_match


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
