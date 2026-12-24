"""The `templates` command is what a user runs when a verdict says the document type is unknown.

The registry once listed four types and loaded one, so these tests pin the command's
output to the types the package ships.
"""
import json

from docauth.cli import main


def test_templates_command_lists_every_installed_type(capsys):
    assert main(["templates"]) == 0
    out = capsys.readouterr().out
    for name in ("land_record", "caste_certificate", "ration_card", "income_proof"):
        assert name in out


def test_templates_json_reports_the_canvas_and_fields(capsys):
    assert main(["templates", "--json"]) == 0
    payload = json.loads(capsys.readouterr().out)
    names = {entry["document_type"] for entry in payload}
    assert {"land_record", "caste_certificate", "ration_card", "income_proof"} <= names
    assert all(entry["synthetic"] for entry in payload)
    assert all(entry["fields"] for entry in payload)
    assert all(len(entry["canvas"]) == 2 for entry in payload)
