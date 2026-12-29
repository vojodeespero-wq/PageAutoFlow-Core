"""比較ベンチマーク評価指標および実行スモークテスト。"""
from __future__ import annotations

from benchmarks.metrics import (
    character_error_rate,
    column_purity,
    compute_anchor_order_tau,
    compute_cell_f1,
    compute_heading_f1,
    compute_teds,
    extract_headings_from_markdown,
    extract_tables_from_markdown,
    kendall_tau,
    normalized_edit_similarity,
    pairwise_order_accuracy,
)


def test_reading_order_metrics_exact_and_reversed() -> None:
    gold = ["a", "b", "c", "d"]
    assert kendall_tau(gold, gold) == 1.0
    assert kendall_tau(list(reversed(gold)), gold) == -1.0
    assert pairwise_order_accuracy(gold, gold) == 1.0
    assert pairwise_order_accuracy(list(reversed(gold)), gold) == 0.0
    assert normalized_edit_similarity(gold, gold) == 1.0
    assert column_purity({"a": 10, "b": 10, "c": 20, "d": 20}, {"a": 0, "b": 0, "c": 1, "d": 1}) == 1.0


def test_teds_gfm_and_html_equivalence() -> None:
    gold_html = (
        "<table><thead><tr><th>項目</th><th>値</th></tr></thead>"
        "<tbody><tr><td>A</td><td>10</td></tr><tr><td>B</td><td>20</td></tr></tbody></table>"
    )
    pred_gfm = "| 項目 | 値 |\n| --- | --- |\n| A | 10 |\n| B | 20 |"
    assert compute_teds(pred_gfm, gold_html, structure_only=False) == 1.0
    assert compute_teds(pred_gfm, gold_html, structure_only=True) == 1.0

    # テキストだけ違えば TEDS < 1.0、TEDS-Struct == 1.0
    pred_typo = "| 項目 | 値 |\n| --- | --- |\n| A | 99 |\n| B | 20 |"
    assert compute_teds(pred_typo, gold_html, structure_only=False) < 1.0
    assert compute_teds(pred_typo, gold_html, structure_only=True) == 1.0

    # 結合セル崩れは構造スコアも減点
    gold_span = (
        '<table><thead><tr><th rowspan="2">区分</th><th colspan="2">2025</th></tr>'
        "<tr><th>売上</th><th>利益</th></tr></thead>"
        "<tbody><tr><td>東</td><td>10</td><td>5</td></tr></tbody></table>"
    )
    pred_flat = "| 区分 | 2025 | 売上 |\n| --- | --- | --- |\n| 東 | 10 | 5 |"
    assert compute_teds(pred_flat, gold_span, structure_only=True) < 0.8


def test_cell_f1_and_span_acc() -> None:
    gold = (
        '<table><thead><tr><th colspan="2">見出し</th></tr></thead>'
        "<tbody><tr><td>X</td><td>Y</td></tr></tbody></table>"
    )
    res_ok = compute_cell_f1(gold, gold)
    assert res_ok["f1"] == 1.0
    assert res_ok["span_acc"] == 1.0

    res_empty = compute_cell_f1("", gold)
    assert res_empty["f1"] == 0.0
    assert res_empty["span_acc"] == 0.0


def test_cer_anchor_and_markdown_extractors() -> None:
    assert character_error_rate("こんにちは 世界", "こんにちは世界") == 0.0
    assert character_error_rate("あい", "あいうえ") == 0.5
    assert character_error_rate("<table><tr><td>A</td><td>10</td></tr></table>", "A10", strip_markup=True) == 0.0
    assert character_error_rate("# 見出し\n| A | B |\n| --- | --- |\n| 1 | 2 |", "見出しAB12", strip_markup=True) == 0.0

    md = (
        "# 大見出し\n\n左段の文章です。右段の文章です。\n\n"
        "| 列1 | 列2 |\n| --- | --- |\n| 1 | 2 |\n\n"
        "<table><tbody><tr><td>X</td></tr></tbody></table>\n"
    )
    tau, rec, hits = compute_anchor_order_tau(md, ["左段の文章", "右段の文章"])
    assert tau == 1.0 and rec == 1.0 and hits == 2

    tbls = extract_tables_from_markdown(md)
    assert len(tbls) == 2

    hs = extract_headings_from_markdown(md)
    hf = compute_heading_f1(hs, [(1, "大見出し")])
    assert hf["text_f1"] == 1.0
    assert hf["exact_level_f1"] == 1.0
