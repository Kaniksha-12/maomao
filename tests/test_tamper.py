import datetime as dt

import cv2
import numpy as np

from docauth import mutations, synth, tamper
from docauth.config import Config

CFG = Config()


def test_date_order_is_a_blocking_rule():
    res = tamper.date_check({"date_of_issue": dt.date(2026, 5, 1), "valid_until": dt.date(2025, 5, 1)},
                            today=dt.date(2026, 12, 19))
    assert res["score"] < 0.7
    assert any(r["code"] == "TAMPER_DATE_ORDER" and r["severity"] == "block" for r in res["reasons"])


def test_future_date_warns():
    res = tamper.date_check({"date_of_issue": dt.date(2030, 1, 1)}, today=dt.date(2026, 12, 19))
    assert any(r["code"] == "TAMPER_DATE_FUTURE" for r in res["reasons"])


def test_clean_dates_pass():
    res = tamper.date_check({"date_of_issue": dt.date(2026, 2, 5), "valid_until": dt.date(2027, 2, 4)},
                            today=dt.date(2026, 12, 19))
    assert res["score"] == 1.0 and not res["reasons"]


def test_repeated_digit_group_is_flagged():
    res = tamper.duplicate_digits_check({"record_no": "RR-202026-0913"})
    assert res["score"] < 1.0
    assert any(r["code"] == "TAMPER_DUPLICATE_DIGITS" for r in res["reasons"])


def test_ordinary_number_is_not_flagged():
    res = tamper.duplicate_digits_check({"record_no": "RR-2026-00913", "card_no": "2334 5567 8891"})
    assert res["score"] == 1.0 and not res["flagged"]


def _warped(doc_type, mutate=None):
    img, meta = synth.render_document(doc_type)
    if mutate:
        img = mutate(img, meta)
    return cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR), meta


def test_white_out_field_is_caught():
    def white_out(img, meta):
        return mutations.change_name(img, meta["fields"]["owner_name"])
    bgr, meta = _warped("land_record", white_out)
    res = tamper.overwrite_check(bgr, meta["fields"], CFG)
    assert any(r["code"] == "TAMPER_FIELD_OVERWRITE" for r in res["reasons"])


def test_clean_field_has_no_overwrite_warning():
    bgr, meta = _warped("land_record")
    res = tamper.overwrite_check(bgr, meta["fields"], CFG)
    assert res["score"] == 1.0


def test_copied_seal_is_detected():
    def copy_seal(img, meta):
        return mutations.paste_seal(img, meta["seal"], (200, 930))
    bgr, meta = _warped("land_record", copy_seal)
    res = tamper.seal_check(bgr, meta["seal"], CFG)
    assert res["seals_found"] >= 2
    assert any(r["code"] == "TAMPER_SEAL_DUPLICATE" for r in res["reasons"])


def test_single_seal_is_not_flagged():
    bgr, meta = _warped("land_record")
    res = tamper.seal_check(bgr, meta["seal"], CFG)
    assert res["seals_found"] == 1
    assert not res["reasons"]


def test_ela_returns_a_number_for_a_clean_page():
    bgr, _ = _warped("land_record")
    res = tamper.ela_check(bgr, CFG)
    assert 0.0 <= res["hotspot_ratio"] <= 1.0
    assert res["page_ela_median"] >= 0.0
