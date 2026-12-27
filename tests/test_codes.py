"""The reason-code table is the app's stable contract, so it gets its own test.

Nothing else in the suite touches this table. A code that a module passes but
the table does not define would surface as a KeyError on a real photo, and a
row that lost its Hindi line would ship an empty message to the phone. Both
are cheap to catch here.
"""
from __future__ import annotations

import re
from pathlib import Path

import pytest

from docauth import codes

PACKAGE = Path(codes.__file__).resolve().parent
SEVERITIES = {codes.BLOCK, codes.WARN, codes.INFO}

# codes.reason("NAME", ...) or codes.reason(
#     "NAME",
CALL = re.compile(r"codes\.reason\(\s*[\"']([A-Z0-9_]+)[\"']")


def test_every_row_keeps_its_shape():
    for code, row in codes._TABLE.items():
        assert re.fullmatch(r"[A-Z][A-Z0-9_]+", code), code
        check, severity, en, hi, source = row
        assert check, code
        assert severity in SEVERITIES, code
        assert source, code
        assert en.strip(), code
        assert hi.strip(), code
        # a Hindi line that was never written would repeat the English one
        assert en != hi, code


def test_codes_tuple_matches_the_table():
    assert list(codes.CODES) == sorted(set(codes.CODES))
    assert set(codes.CODES) == set(codes._TABLE)


def test_reason_returns_the_contract_shape():
    out = codes.reason("BLUR_HIGH", measured=12.5, threshold=40.0)
    assert out["code"] == "BLUR_HIGH"
    assert out["check"] == "quality"
    assert out["severity"] == codes.BLOCK
    assert set(out["message"]) == {"en", "hi"}
    assert out["measured"] == 12.5 and out["threshold"] == 40.0


def test_reason_can_override_the_default_severity():
    assert codes.reason("BLUR_MODERATE", severity=codes.INFO)["severity"] == codes.INFO


def test_reason_fills_in_the_field_name():
    out = codes.reason("FIELD_NOT_FOUND", field="owner_name")
    assert out["field"] == "owner_name"
    assert "owner_name" in out["message"]["en"]
    assert "{field}" not in out["message"]["en"]
    assert "{field}" not in out["message"]["hi"]


def test_an_unknown_code_is_a_loud_error():
    with pytest.raises(KeyError):
        codes.reason("NOT_A_REAL_CODE")


def test_every_code_the_package_uses_exists():
    used = {}
    for path in PACKAGE.glob("*.py"):
        for name in CALL.findall(path.read_text(encoding="utf-8")):
            used.setdefault(name, []).append(path.name)
    assert used, "no literal reason codes found - did the call style change?"
    missing = {name: where for name, where in used.items() if name not in codes._TABLE}
    assert not missing, f"codes used but not defined: {missing}"
