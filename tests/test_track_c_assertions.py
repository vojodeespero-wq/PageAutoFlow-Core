"""Track C 公開実文書アサーション評価器・レジストリスキーマの単体テスト。"""
from __future__ import annotations

import json
from pathlib import Path

from benchmarks.track_c.assertions import evaluate_page_assertions


def test_track_c_all_assertion_types() -> None:
    md = (
        "# 研究背景\n\n"
        "本論文では文書解析手法を比較する。\n"
        "実験結果は次の表に示す。\n\n"
        "| 手法 | TEDS |\n| --- | --- |\n| 従来法 | 0.81 |\n| 提案法 | 0.94 |\n"
    )
    assertions = [
        {"id": "a1", "type": "present", "text": "文書解析手法"},
        {"id": "a2", "type": "absent", "text": "無関係なランニングヘッダ"},
        {"id": "a3", "type": "order", "items": ["研究背景", "本論文では", "実験結果は"]},
        {"id": "a4", "type": "table_cell", "row_key": "提案法", "value": "0.94"},
        {"id": "a5", "type": "heading", "text": "研究背景", "level": 1},
    ]
    res = evaluate_page_assertions(md, assertions)
    assert res["passed"] == 5
    assert res["total"] == 5
    assert res["pass_rate"] == 1.0


def test_track_c_no_table_and_failures() -> None:
    md = "通常の段落テキストのみ。\n\n| A | B |\n| --- | --- |\n| 1 | 2 |\n"
    assertions = [
        {"id": "n1", "type": "no_table"},
        {"id": "o1", "type": "order", "items": ["B", "A"]},
        {"id": "t1", "type": "table_cell", "row_key": "A", "value": "99"},
    ]
    res = evaluate_page_assertions(md, assertions)
    assert res["passed"] == 0
    assert res["total"] == 3


def test_track_c_registry_schema_if_present() -> None:
    reg_path = Path("benchmarks/track_c/registry.json")
    if not reg_path.exists():
        return
    data = json.loads(reg_path.read_text(encoding="utf-8"))
    assert "documents" in data and isinstance(data["documents"], list)
    for doc in data["documents"]:
        for key in ("doc_id", "title", "license", "url", "pages"):
            assert key in doc
        for p in doc["pages"]:
            assert "page" in p and "assertions" in p
