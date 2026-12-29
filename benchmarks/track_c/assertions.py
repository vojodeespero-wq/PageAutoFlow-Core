"""
Track C: olmOCR-bench 型 機械判定アサーション評価器

サポートする 6 種のアサーション:
- present   : 必須テキストが出力に含まれること
- absent    : 不要ノイズ・柱・ノンブルが含まれないこと
- order     : 指定文字列列がこの順序で出現すること
- table_cell: 抽出表（GFM / HTML）の同一行内に key と value が共存すること
- heading   : 指定テキストが見出し (#) として抽出されていること
- no_table  : 非表ページで表ブロックが 0 件であること
"""
from __future__ import annotations

from typing import Any, Dict, List, Sequence

from benchmarks.metrics import (
    _expand_tree_to_cells,
    extract_headings_from_markdown,
    extract_tables_from_markdown,
    normalize_text,
    normalized_edit_similarity,
    parse_table_to_normalized_tree,
)


def _check_present(norm_pred: str, assertion: Dict[str, Any]) -> bool:
    target = normalize_text(str(assertion.get("text", "")), remove_spaces=True)
    return bool(target) and (target in norm_pred)


def _check_absent(norm_pred: str, assertion: Dict[str, Any]) -> bool:
    target = normalize_text(str(assertion.get("text", "")), remove_spaces=True)
    return bool(target) and (target not in norm_pred)


def _check_order(norm_pred: str, assertion: Dict[str, Any]) -> bool:
    items: Sequence[str] = assertion.get("items", [])
    if len(items) < 2:
        return True
    prev_pos = -1
    for item in items:
        norm_item = normalize_text(str(item), remove_spaces=True)
        if not norm_item:
            return False
        pos = norm_pred.find(norm_item, prev_pos + 1 if prev_pos >= 0 else 0)
        if pos < 0:
            # 前方一致で既に過ぎた可能性も許容せず厳密に単調増加を要求
            return False
        prev_pos = pos
    return True


def _check_table_cell(tables: Sequence[str], assertion: Dict[str, Any]) -> bool:
    """抽出されたいずれかの表の同一行内に row_key と value の両方が含まれるかを判定する。"""
    row_key = normalize_text(str(assertion.get("row_key", "")), remove_spaces=True)
    value = normalize_text(str(assertion.get("value", "")), remove_spaces=True)
    if not row_key or not value:
        return False

    for tbl in tables:
        tree = parse_table_to_normalized_tree(tbl)
        cells = _expand_tree_to_cells(tree)
        rows_map: Dict[int, List[str]] = {}
        for r_idx, _c_idx, _rs, _cs, txt in cells:
            rows_map.setdefault(r_idx, []).append(txt)
        for row_texts in rows_map.values():
            joined = "".join(row_texts)
            if row_key in joined and value in joined:
                return True
    return False


def _check_heading(headings: Sequence[tuple[int, str]], assertion: Dict[str, Any]) -> bool:
    target = normalize_text(str(assertion.get("text", "")), remove_spaces=True)
    req_level = assertion.get("level")
    if not target:
        return False
    for lvl, h_txt in headings:
        if req_level is not None and lvl != int(req_level):
            continue
        if target == h_txt or target in h_txt or normalized_edit_similarity(target, h_txt) >= 0.8:
            return True
    return False


def evaluate_assertion(
    norm_pred: str,
    tables: Sequence[str],
    headings: Sequence[tuple[int, str]],
    assertion: Dict[str, Any],
) -> Dict[str, Any]:
    """単一アサーションを判定し、結果辞書を返す。"""
    a_type = str(assertion.get("type", "")).strip().lower()
    if a_type == "present":
        passed = _check_present(norm_pred, assertion)
    elif a_type == "absent":
        passed = _check_absent(norm_pred, assertion)
    elif a_type == "order":
        passed = _check_order(norm_pred, assertion)
    elif a_type == "table_cell":
        passed = _check_table_cell(tables, assertion)
    elif a_type == "heading":
        passed = _check_heading(headings, assertion)
    elif a_type == "no_table":
        passed = len(tables) == 0
    else:
        raise ValueError(f"未対応のアサーション種別です: {a_type}")

    return {
        "id": str(assertion.get("id", "")),
        "type": a_type,
        "description": str(assertion.get("description", "")),
        "passed": passed,
    }


def evaluate_page_assertions(
    pred_text: str,
    assertions: Sequence[Dict[str, Any]],
) -> Dict[str, Any]:
    """1 ページ分の出力テキストに対して全アサーションを評価・集計する。"""
    norm_pred = normalize_text(pred_text, remove_spaces=True)
    tables = extract_tables_from_markdown(pred_text)
    headings = extract_headings_from_markdown(pred_text)

    results = [evaluate_assertion(norm_pred, tables, headings, a) for a in assertions]
    total = len(results)
    passed = sum(1 for r in results if r["passed"])
    rate = (float(passed) / float(total)) if total > 0 else 1.0

    by_type: Dict[str, Dict[str, int]] = {}
    for r in results:
        bucket = by_type.setdefault(r["type"], {"passed": 0, "total": 0})
        bucket["total"] += 1
        if r["passed"]:
            bucket["passed"] += 1

    return {
        "passed": passed,
        "total": total,
        "pass_rate": rate,
        "num_tables": len(tables),
        "num_headings": len(headings),
        "by_type": by_type,
        "details": results,
    }
