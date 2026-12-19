import datetime as dt

from docauth import fields


def test_parse_common_date_formats():
    assert fields.parse_date("14/03/2026") == dt.date(2026, 3, 14)
    assert fields.parse_date("14-03-2026") == dt.date(2026, 3, 14)
    assert fields.parse_date("12 Mar 2023") == dt.date(2023, 3, 12)
    assert fields.parse_date("nothing here") is None


def test_region_guided_extraction_prefers_the_box():
    ocr = {
        "available": True,
        "words": [
            {"text": "Ramesh", "conf": 90.0, "bbox": [410, 300, 60, 18]},
            {"text": "Patil", "conf": 88.0, "bbox": [475, 300, 45, 18]},
            {"text": "Other", "conf": 80.0, "bbox": [410, 900, 50, 18]},
        ],
        "lines": [{"text": "Owner name : Other", "bbox": [100, 900, 300, 20], "conf": 80.0}],
    }
    res = fields.extract_fields("land_record", ocr, {"owner_name": [400, 290, 700, 330]})
    entry = res["fields"]["owner_name"]
    assert entry["value"] == "Ramesh Patil"
    assert entry["source"] == "region"


def test_missing_field_reports_not_found():
    ocr = {"available": True, "words": [], "lines": []}
    res = fields.extract_fields("income_proof", ocr, {})
    assert any(r["code"] == "FIELD_NOT_FOUND" for r in res["reasons"])


def test_unknown_document_type_returns_nothing():
    res = fields.extract_fields("nope", {"available": True, "words": [], "lines": []}, {})
    assert res["fields"] == {}
