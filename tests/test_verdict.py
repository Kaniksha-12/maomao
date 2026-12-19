from docauth import verdict
from docauth.config import Config

CFG = Config()

OK_CAPTURE = {"status": "ok", "score": 95.0, "reasons": []}
BAD_CAPTURE = {"status": "retake", "score": 10.0,
               "reasons": [{"code": "BLUR_HIGH", "check": "quality", "severity": "block",
                            "source": "heuristic", "message": {"en": "blurry", "hi": "धुंधली"}}]}
GOOD_TEMPLATE = {"status": "matched", "score": 0.98, "document_type": "land_record",
                 "reasons": [{"code": "TEMPLATE_MATCHED", "check": "template", "severity": "info",
                              "source": "heuristic", "message": {"en": "ok", "hi": "ठीक"}}]}
NO_OCR = {"available": True, "reasons": [], "text": "x"}
GOOD_TAMPER = {"score": 1.0, "reasons": []}
GOOD_FIELDS = {"fields": {k: {"value": "x", "valid": True} for k in
                          ("owner_name", "father_name", "village", "plot_no", "area",
                           "record_no", "date_of_issue", "issuing_authority")},
               "reasons": []}


def test_bad_capture_short_circuits_to_retake():
    res = verdict.merge(BAD_CAPTURE, GOOD_TEMPLATE, NO_OCR, GOOD_TAMPER, GOOD_FIELDS, CFG)
    assert res["action"] == "retake"
    assert res["verdict"] is None
    assert res["score"] is None
    # only the capture reason is reported: nothing else is meaningful on a bad photo
    assert [r["code"] for r in res["reasons"]] == ["BLUR_HIGH"]


def test_clean_document_is_green():
    res = verdict.merge(OK_CAPTURE, GOOD_TEMPLATE, NO_OCR, GOOD_TAMPER, GOOD_FIELDS, CFG)
    assert res["verdict"] == "green"
    assert res["action"] == "accept"
    assert any(r["code"] == "ALL_CHECKS_PASSED" for r in res["reasons"])


def test_any_warning_caps_at_yellow():
    tamper = {"score": 0.95, "reasons": [{"code": "TAMPER_FIELD_OVERWRITE", "check": "tamper",
                                          "severity": "warn", "source": "heuristic",
                                          "message": {"en": "x", "hi": "x"}}]}
    res = verdict.merge(OK_CAPTURE, GOOD_TEMPLATE, NO_OCR, tamper, GOOD_FIELDS, CFG)
    assert res["verdict"] == "yellow"
    assert res["action"] == "review"


def test_blocking_reason_is_red():
    tamper = {"score": 0.9, "reasons": [{"code": "TAMPER_DATE_ORDER", "check": "tamper",
                                         "severity": "block", "source": "rule",
                                         "message": {"en": "x", "hi": "x"}}]}
    res = verdict.merge(OK_CAPTURE, GOOD_TEMPLATE, NO_OCR, tamper, GOOD_FIELDS, CFG)
    assert res["verdict"] == "red"


def test_missing_template_is_excluded_from_the_score():
    tpl = {"status": "insufficient_template", "score": None, "document_type": None, "reasons": []}
    res = verdict.merge(OK_CAPTURE, tpl, NO_OCR, GOOD_TAMPER, {"fields": {}, "reasons": []}, CFG)
    assert res["components"]["layout"] is None
    assert res["score"] is not None   # tamper still contributes


def test_field_score_counts_found_fields():
    fields = {"fields": {"owner_name": {"value": "a", "valid": True},
                         "father_name": {"value": None, "valid": False}}}
    assert verdict.field_score("land_record", fields) is not None
    assert verdict.field_score("unknown_type", fields) is None
