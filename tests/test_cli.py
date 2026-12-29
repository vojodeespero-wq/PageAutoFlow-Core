"""
PageAutoFlow-Core CLI 単体テスト
"""
from __future__ import annotations

import json
from pathlib import Path

from kkocr.cli import main


def test_cli_info_json(capsys):
    rc = main(["info", "--json"])
    assert rc == 0
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["name"] == "PageAutoFlow-Core"
    assert "version" in payload
    assert "python" in payload


def test_cli_verify_no_token_text(tmp_path: Path, capsys):
    sample = tmp_path / "plain.md"
    sample.write_text("# Hello\nNo signature here.\n", encoding="utf-8")
    rc = main(["verify", str(sample), "--json"])
    assert rc == 1
    out = capsys.readouterr().out
    payload = json.loads(out)
    assert payload["status"] == "no_token"
    assert payload["valid"] is False


def test_cli_inspect_pdf_missing_file(tmp_path: Path):
    missing = tmp_path / "does_not_exist.pdf"
    rc = main(["inspect-pdf", str(missing)])
    assert rc == 1
