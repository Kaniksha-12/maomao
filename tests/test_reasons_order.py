"""The order of the reasons is part of what the phone shows.

The app lists them top-down, so a blocking reason that lands below a note reads
as a warning. sort_reasons is the only thing that decides that order, and
nothing tested it.
"""
from __future__ import annotations

from docauth import codes, verdict
from docauth.config import Config

CFG = Config()


def _reason(code: str, severity: str, check: str = "quality") -> dict:
    return codes.reason(code, severity=severity)


def test_blocks_come_before_warnings_before_notes():
    reasons = [
        _reason("ALL_CHECKS_PASSED", codes.INFO),
        _reason("BLUR_MODERATE", codes.WARN),
        _reason("BLUR_HIGH", codes.BLOCK),
    ]

    ordered = [r["severity"] for r in verdict.sort_reasons(reasons)]

    assert ordered == [codes.BLOCK, codes.WARN, codes.INFO]


def test_reasons_of_the_same_severity_are_grouped_by_check():
    reasons = [
        _reason("TAMPER_ELA_HOTSPOT", codes.WARN, check="tamper"),
        _reason("BLUR_MODERATE", codes.WARN, check="quality"),
        _reason("GLARE_MODERATE", codes.WARN, check="quality"),
    ]

    checks = [r["check"] for r in verdict.sort_reasons(reasons)]

    assert checks == ["quality", "quality", "tamper"]


def test_the_same_list_sorts_the_same_way_twice():
    reasons = [
        _reason("GLARE_MODERATE", codes.WARN, check="quality"),
        _reason("BLUR_MODERATE", codes.WARN, check="quality"),
        _reason("BLUR_HIGH", codes.BLOCK, check="quality"),
    ]

    first = [r["code"] for r in verdict.sort_reasons(reasons)]
    second = [r["code"] for r in verdict.sort_reasons(list(reasons))]

    assert first == second


def test_an_unknown_severity_sinks_to_the_bottom():
    odd = _reason("BLUR_MODERATE", "something-new")

    ordered = verdict.sort_reasons([odd, _reason("BLUR_HIGH", codes.BLOCK)])

    assert ordered[-1]["severity"] == "something-new"


def test_merge_returns_the_reasons_already_sorted():
    capture = {"status": "ok", "score": 95.0, "reasons": []}
    template_result = {
        "status": "matched",
        "score": 0.97,
        "document_type": "land_record",
        "reasons": [_reason("TEMPLATE_MATCHED", codes.INFO, check="template")],
    }
    ocr = {"available": True, "reasons": [], "text": "x"}
    tamper = {
        "score": 0.9,
        "reasons": [
            _reason("TAMPER_DATE_ORDER", codes.BLOCK, check="tamper"),
            _reason("TAMPER_FIELD_OVERWRITE", codes.WARN, check="tamper"),
        ],
    }
    field_result = {"fields": {}, "reasons": [_reason("FIELD_NOT_FOUND", codes.WARN, check="ocr")]}

    result = verdict.merge(capture, template_result, ocr, tamper, field_result, CFG)
    severities = [r["severity"] for r in result["reasons"]]

    assert severities[0] == codes.BLOCK
    assert severities == sorted(severities, key=lambda s: verdict.SEVERITY_ORDER.get(s, 3))
    assert result["verdict"] == "red"
