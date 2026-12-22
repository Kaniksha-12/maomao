import json
from pathlib import Path
import subprocess
import sys

import pytest

from docauth.cli import main


ROOT = Path(__file__).resolve().parents[1]


def test_quiet_requires_an_output_path(capsys):
    with pytest.raises(SystemExit) as error:
        main(["check", "unused.jpg", "--quiet"])
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "--quiet requires --out" in captured.err


def test_quiet_writes_a_result_without_stdout(tmp_path, capsys):
    output = tmp_path / "verdict.json"
    assert main(["check", str(tmp_path / "missing.jpg"), "--quiet", "--out", str(output)]) == 0
    assert capsys.readouterr().out == ""
    result = json.loads(output.read_text(encoding="utf-8"))
    assert result["action"] == "retake"
    assert result["reasons"][0]["code"] == "IMAGE_UNREADABLE"


def test_output_cannot_overwrite_the_input(tmp_path, capsys):
    image = tmp_path / "original.jpg"
    image.write_bytes(b"keep these source bytes")
    with pytest.raises(SystemExit) as error:
        main(["check", str(image), "--out", str(image)])
    assert error.value.code == 2
    assert "must not overwrite the input image" in capsys.readouterr().err
    assert image.read_bytes() == b"keep these source bytes"


@pytest.mark.parametrize("selection, error_text", [
    (["--types", "typo"], "invalid choice"),
    (["--types", "land_record", "--variants", "typo"], "unknown variant"),
])
def test_dataset_generator_rejects_bad_filters_before_creating_output(tmp_path, selection, error_text):
    output = tmp_path / "dataset"
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/generate_dataset.py"), "--out", str(output), *selection],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert error_text in result.stderr
    assert not output.exists()


def test_evaluator_leaves_existing_report_when_filter_matches_nothing(tmp_path):
    manifest = {"images": [{"document_type": "land_record"}]}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    report = tmp_path / "report.json"
    report.write_text('{"existing": true}', encoding="utf-8")
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts/evaluate.py"), "--dataset", str(tmp_path),
         "--out", str(report), "--types", "ration_card"],
        capture_output=True, text=True, check=False,
    )
    assert result.returncode == 2
    assert "no images match" in result.stderr
    assert json.loads(report.read_text(encoding="utf-8")) == {"existing": True}
