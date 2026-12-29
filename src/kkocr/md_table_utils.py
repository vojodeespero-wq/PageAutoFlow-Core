"""
PageAutoFlow 横書き表（テーブル）検出・Markdown テーブル整形ユーティリティ

microsoft/markitdown (_pdf_converter.py) の座標ベース列クラスタリングおよび
表品質検証ロジックを参考に、OCR の横書き StructuredLine から
GFM (GitHub Flavored Markdown) テーブルを検出・整形する。
"""
import re
from dataclasses import dataclass
from statistics import median
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from kkocr.builders.table_renderer_utils import format_markdown_table
from .md_text_utils import (
    RE_CHAPTER_HEADING,
    RE_SECTION_HEADING,
    SENTENCE_END_CHARS,
    join_two_text_segments,
)


@dataclass(frozen=True)
class TableDetectionThresholds:
    """baseline_thickness 基準の表検出・レイアウト判定閾値セット。"""

    baseline_thickness: float
    y_tol: float
    h_tol: float
    max_dy: float
    max_row_gap: float
    col_near_tol: float
    col_center_tol: float
    col_merge_gap_tol: float
    col_merge_center_tol: float
    default_median_dy: float
    wrap_dy_limit: float
    single_col_dy_limit: float
    narrow_gap_thresh: float
    standard_col_gap: float
    narrow_col_gap: float
    touch_col_gap: float
    center_margin: float
    wide_col_gap: float
    prose_seg_max_y_gap: float
    subheader_align_tol: float
    subheader_y_gap: float
    para_align_tol: float
    tail_max_dy: float
    h2_protect_min_size: float

    @classmethod
    def from_baseline(cls, baseline_thickness: float) -> "TableDetectionThresholds":
        """基準文字太さから表検出用の各種閾値を一括算出する。"""
        return cls(
            baseline_thickness=baseline_thickness,
            y_tol=max(6.0, baseline_thickness * 0.55),
            h_tol=max(25.0, baseline_thickness * 1.5),
            max_dy=max(55.0, baseline_thickness * 3.5),
            max_row_gap=max(180.0, baseline_thickness * 12.0),
            col_near_tol=max(12.0, baseline_thickness * 0.8),
            col_center_tol=max(35.0, baseline_thickness * 2.0),
            col_merge_gap_tol=max(12.0, baseline_thickness * 0.7),
            col_merge_center_tol=max(30.0, baseline_thickness * 1.8),
            default_median_dy=max(22.0, baseline_thickness * 1.8),
            wrap_dy_limit=max(28.0, baseline_thickness * 1.65),
            single_col_dy_limit=max(42.0, baseline_thickness * 2.5),
            narrow_gap_thresh=max(6.0, baseline_thickness * 0.3),
            standard_col_gap=max(24.0, baseline_thickness * 1.4),
            narrow_col_gap=max(6.0, baseline_thickness * 0.35),
            touch_col_gap=-max(8.0, baseline_thickness * 0.5),
            center_margin=max(12.0, baseline_thickness * 0.6),
            wide_col_gap=max(45.0, baseline_thickness * 2.5),
            prose_seg_max_y_gap=max(60.0, baseline_thickness * 3.8),
            subheader_align_tol=max(18.0, baseline_thickness * 1.0),
            subheader_y_gap=max(55.0, baseline_thickness * 3.0),
            para_align_tol=max(20.0, baseline_thickness * 1.5),
            tail_max_dy=max(36.0, baseline_thickness * 2.2),
            h2_protect_min_size=max(28.0, baseline_thickness * 1.6),
        )


def _filter_table_eligible_indices(
    lines: Sequence[Any],
    *,
    require_non_heading: bool = False,
) -> List[int]:
    """表候補の行グループ化対象となる行インデックスを抽出する。"""
    return [
        idx
        for idx, l in enumerate(lines)
        if (not require_non_heading or l.heading_level == 0)
        and not getattr(l, "is_visual_region", False)
        and not l.is_caption_or_note
        and not l.is_toc_item
        and not l.is_toc_chapter
        and not l.speaker_prefix
        and not getattr(l, "table_markdown", "")
    ]


def _is_spanning_long_prose(line: Any, region_span: float) -> bool:
    """表の全幅近くを横断する独立した長文段落であるかを判定する。"""
    txt = line.text.strip()
    return float(line.width) > region_span * 0.75 and len(txt) > 50 and "。" in txt


def _find_column_cluster_candidates(
    clusters: List[Dict[str, Any]],
    row_id: int,
    left: float,
    right: float,
    center: float,
    near_tol: float,
    center_tol: float,
) -> Tuple[List[Tuple[int, float]], List[Tuple[int, float]]]:
    """既存列クラスタから重複候補・近接候補を収集する。"""
    overlapping_cands: List[Tuple[int, float]] = []
    near_cands: List[Tuple[int, float]] = []
    for c_i, cl in enumerate(clusters):
        if row_id in cl["row_ids"]:
            continue
        ov = min(right, cl["right"]) - max(left, cl["left"])
        if ov > 0.0:
            overlapping_cands.append((c_i, ov))
        else:
            gap = max(left - cl["right"], cl["left"] - right)
            cl_center = sum(cl["centers"]) / len(cl["centers"])
            if gap <= near_tol and abs(center - cl_center) <= center_tol:
                near_cands.append((c_i, gap))
    return overlapping_cands, near_cands


def _try_bridge_column_clusters(
    clusters: List[Dict[str, Any]],
    overlapping_cands: List[Tuple[int, float]],
    row_id: int,
    left: float,
    right: float,
    center: float,
    width: float,
) -> str:
    """2つ以上の既存列クラスタと重複する場合の共起判定・架橋統合を行い、結果('deferred'|'merged'|'single')を返す。"""
    overlapping_cands.sort(key=lambda x: x[1], reverse=True)
    ov_indices = [c_i for c_i, _ in overlapping_cands]

    has_cooccurrence = any(
        not clusters[ov_indices[a_i]]["row_ids"].isdisjoint(clusters[ov_indices[b_i]]["row_ids"])
        for a_i in range(len(ov_indices))
        for b_i in range(a_i + 1, len(ov_indices))
    )
    if has_cooccurrence:
        second_idx, second_ov = overlapping_cands[1]
        second_w = clusters[second_idx]["right"] - clusters[second_idx]["left"]
        if second_ov > 10.0 and second_ov > min(width, second_w) * 0.2:
            return "deferred"
        return "single"

    merged_left = min([left] + [clusters[c_i]["left"] for c_i in ov_indices])
    merged_right = max([right] + [clusters[c_i]["right"] for c_i in ov_indices])
    merged_row_ids = {row_id}
    for c_i in ov_indices:
        merged_row_ids.update(clusters[c_i]["row_ids"])

    ov_set = set(ov_indices)
    conflicts_cooccurring = any(
        other_i not in ov_set
        and not merged_row_ids.isdisjoint(other_cl["row_ids"])
        and min(merged_right, other_cl["right"]) - max(merged_left, other_cl["left"]) > 10.0
        for other_i, other_cl in enumerate(clusters)
    )
    if conflicts_cooccurring:
        return "deferred"

    merged_centers = [center]
    for c_i in ov_indices:
        merged_centers.extend(clusters[c_i]["centers"])
    keep_idx = min(ov_indices)
    clusters[keep_idx] = {
        "left": merged_left,
        "right": merged_right,
        "centers": merged_centers,
        "row_ids": merged_row_ids,
    }
    for c_i in sorted(ov_indices, reverse=True):
        if c_i != keep_idx:
            clusters.pop(c_i)
    return "merged"


def _merge_adjacent_column_clusters(
    clusters: List[Dict[str, Any]],
    merge_gap_tol: float,
    merge_center_tol: float,
) -> List[Tuple[float, float, float]]:
    """左端順に並べて同一行非共起の重複・超近接クラスタを統合し、(left, right, center)列を返す。"""
    clusters.sort(key=lambda cl: cl["left"])
    merged: List[Dict[str, Any]] = []
    for cl in clusters:
        if merged and merged[-1]["row_ids"].isdisjoint(cl["row_ids"]):
            prev = merged[-1]
            prev_center = sum(prev["centers"]) / len(prev["centers"])
            cl_center = sum(cl["centers"]) / len(cl["centers"])
            overlap = min(prev["right"], cl["right"]) - max(prev["left"], cl["left"])
            gap = cl["left"] - prev["right"]
            if overlap > 0.0 or (gap <= merge_gap_tol and abs(cl_center - prev_center) <= merge_center_tol):
                prev["left"] = min(prev["left"], cl["left"])
                prev["right"] = max(prev["right"], cl["right"])
                prev["centers"].extend(cl["centers"])
                prev["row_ids"].update(cl["row_ids"])
                continue
        merged.append(cl)
    return [(cl["left"], cl["right"], sum(cl["centers"]) / len(cl["centers"])) for cl in merged]


def _cluster_column_intervals(
    lines: List[Any],
    region_rows: List[Dict[str, Any]],
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> List[Tuple[float, float, float]]:
    """
    セルの水平区間 [x, x + width] および中心座標を用いて列区間をクラスタリングする。
    同一行内で共起するセル同士は別列として分離し、複数列をまたぐ結合セルは
    既存列の区間拡張には使わず割り当てフェーズで処理する。
    """
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    cell_items: List[Tuple[int, float, float, float, float, bool]] = []
    for row_id, rg in enumerate(region_rows):
        is_multi_row = len(rg["indices"]) >= 2
        for idx in rg["indices"]:
            l = lines[idx]
            left = float(l.x)
            width = max(1.0, float(l.width))
            cell_items.append((row_id, left, left + width, left + width * 0.5, width, is_multi_row))

    if not cell_items:
        return []

    cell_items.sort(key=lambda item: (0 if item[5] else 1, item[4], item[1]))
    clusters: List[Dict[str, Any]] = []
    deferred_spanning: List[Tuple[int, float, float, float, float, bool]] = []

    for item in cell_items:
        row_id, left, right, center, width, _ = item
        overlapping_cands, near_cands = _find_column_cluster_candidates(
            clusters, row_id, left, right, center, th.col_near_tol, th.col_center_tol
        )
        if len(overlapping_cands) >= 2:
            status = _try_bridge_column_clusters(clusters, overlapping_cands, row_id, left, right, center, width)
            if status == "deferred":
                deferred_spanning.append(item)
                continue
            if status == "merged":
                continue

        target_idx: Optional[int] = None
        if overlapping_cands:
            overlapping_cands.sort(key=lambda x: x[1], reverse=True)
            target_idx = overlapping_cands[0][0]
        elif near_cands:
            near_cands.sort(key=lambda x: x[1])
            cand_idx = near_cands[0][0]
            new_left = min(clusters[cand_idx]["left"], left)
            new_right = max(clusters[cand_idx]["right"], right)
            conflicts_other = any(
                other_i != cand_idx and min(new_right, other_cl["right"]) - max(new_left, other_cl["left"]) > 4.0
                for other_i, other_cl in enumerate(clusters)
            )
            if not conflicts_other:
                target_idx = cand_idx

        if target_idx is not None:
            cl = clusters[target_idx]
            cl["left"] = min(cl["left"], left)
            cl["right"] = max(cl["right"], right)
            cl["centers"].append(center)
            cl["row_ids"].add(row_id)
        else:
            clusters.append({"left": left, "right": right, "centers": [center], "row_ids": {row_id}})

    if not clusters and deferred_spanning:
        for row_id, left, right, center, _, _ in deferred_spanning:
            clusters.append({"left": left, "right": right, "centers": [center], "row_ids": {row_id}})

    return _merge_adjacent_column_clusters(clusters, th.col_merge_gap_tol, th.col_merge_center_tol)


def _assign_cell_to_column(
    cell_left: float,
    cell_right: float,
    col_intervals: List[Tuple[float, float, float]],
) -> int:
    """
    セルの水平区間 [cell_left, cell_right] を最も適合する列インデックスへ割り当てる。
    複数列をまたぐ結合セルは左端側の主列（または最大重複列）に安全に割り当てる。
    """
    overlaps = [
        min(cell_right, col_r) - max(cell_left, col_l)
        for col_l, col_r, _ in col_intervals
    ]
    positive_indices = [(i, ov) for i, ov in enumerate(overlaps) if ov > 0.0]

    if positive_indices:
        best_i, best_ov = max(positive_indices, key=lambda x: x[1])
        if len(positive_indices) >= 2:
            # 最初の重複列にも最大重複の半分以上（かつ10px超）重なっているなら結合ヘッダとみなし左端列へ
            first_i, first_ov = positive_indices[0]
            if first_i != best_i and first_ov > 10.0 and first_ov >= best_ov * 0.5:
                return first_i
        return best_i

    # 重複がない場合は中心間距離が最小の列を選択
    cell_center = (cell_left + cell_right) * 0.5
    return min(
        range(len(col_intervals)),
        key=lambda i: abs(cell_center - col_intervals[i][2]),
    )


def _merge_wrapped_rows(
    physical_rows: List[Dict[str, Any]],
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> List[List[str]]:
    """
    セル内折り返しによる継続行を直前の論理行の該当セルへ結合する。
    """
    if not physical_rows:
        return []

    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    num_cols = len(physical_rows[0]["cells"])
    dys = [
        physical_rows[i]["cy"] - physical_rows[i - 1]["cy"]
        for i in range(1, len(physical_rows))
        if physical_rows[i]["cy"] > physical_rows[i - 1]["cy"]
    ]
    median_dy = median(dys) if dys else th.default_median_dy
    wrap_dy_limit = th.wrap_dy_limit
    single_col_dy_limit = th.single_col_dy_limit
    sentence_end_chars = ("。", "！", "？", ".", "!", "?")

    logical_rows: List[Dict[str, Any]] = []
    for i, row in enumerate(physical_rows):
        cells = row["cells"]
        non_empty_cols = [c for c, txt in enumerate(cells) if txt]
        if not non_empty_cols:
            continue

        if not logical_rows:
            logical_rows.append({"cells": list(cells), "last_cy": row["cy"]})
            continue

        prev = logical_rows[-1]
        dy = row["cy"] - prev["last_cy"]
        next_dy = (
            physical_rows[i + 1]["cy"] - row["cy"]
            if i + 1 < len(physical_rows)
            else None
        )

        should_merge = False
        # 単一列のみにテキストがある行（表内の折り返し継続行）
        if len(non_empty_cols) == 1 and num_cols >= 2:
            c_idx = non_empty_cols[0]
            if prev["cells"][c_idx] and 0.0 <= dy <= single_col_dy_limit:
                should_merge = True
        # 複数列が同時に折り返した行（先頭列が空で、一部列のみに前論理行の続きがある）
        # 通常のデータ行（短い名詞・英単語セルの連続）を誤結合しないよう、
        # 対象全列の直前セルが明らかな文途中終端または十分な長文であることを要求する
        elif (
            1 < len(non_empty_cols) < num_cols
            and not cells[0]
            and all(prev["cells"][c] for c in non_empty_cols)
        ):
            explicit_cont_suffixes = (
                "、", ",", "，", "（", "(", "「", "『", "【", "[",
                "：", ":", "／", "/", "-", "‐",
            )
            particle_suffixes = ("は", "が", "を", "に", "へ", "で", "の", "て", "と")

            def _is_explicit_continuation(txt: str) -> bool:
                t = txt.strip()
                if t.endswith(explicit_cont_suffixes):
                    return True
                return len(t) >= 8 and t.endswith(particle_suffixes)

            def _is_long_open_cell(txt: str) -> bool:
                t = txt.strip()
                return len(t) >= 16 and not t.endswith(sentence_end_chars)

            all_explicit_cont = all(
                _is_explicit_continuation(prev["cells"][c])
                for c in non_empty_cols
            )
            all_wrappable = all(
                _is_explicit_continuation(prev["cells"][c])
                or _is_long_open_cell(prev["cells"][c])
                for c in non_empty_cols
            )
            is_close_wrap = 0.0 <= dy <= wrap_dy_limit
            is_narrow_pitch = (
                is_close_wrap
                and (
                    dy <= median_dy * 0.85
                    or (next_dy is not None and dy < next_dy * 0.85)
                )
            )
            if (all_explicit_cont and is_close_wrap) or (all_wrappable and is_narrow_pitch):
                should_merge = True

        if should_merge:
            for c in non_empty_cols:
                prev["cells"][c] = join_two_text_segments(prev["cells"][c], cells[c])
            prev["last_cy"] = row["cy"]
        else:
            logical_rows.append({"cells": list(cells), "last_cy": row["cy"]})

    return [lr["cells"] for lr in logical_rows]


def _is_short_key_column(col_cells: Sequence[str]) -> bool:
    """列のセル群が短い見出し・項目名（キー列）として扱えるか判定する。"""
    if not col_cells:
        return False
    lengths = sorted(len(c) for c in col_cells)
    avg_len = sum(lengths) / len(lengths)
    max_len = lengths[-1]
    mid = len(lengths) // 2
    median_len = lengths[mid] if len(lengths) % 2 == 1 else (lengths[mid - 1] + lengths[mid]) / 2
    # OCR誤認識による句読点混入を考慮し、句点なしセルが75%以上であれば許容する
    no_period_count = sum(1 for c in col_cells if "。" not in c and "." not in c)
    no_period_ratio = no_period_count / len(col_cells)
    return avg_len <= 15 and (max_len <= 22 or median_len <= 15) and no_period_ratio >= 0.75


def _looks_like_prose_column(col_cells: Sequence[str]) -> bool:
    """
    2列表の片側列が、折り返しや句読点を含む連続した散文（段組本文）であるかを判定する。
    """
    if len(col_cells) < 3:
        return False
    avg_len = sum(len(c) for c in col_cells) / len(col_cells)
    if avg_len < 14.0:
        return False

    prose_like_count = 0
    for idx, cell in enumerate(col_cells):
        s = cell.strip()
        if not s:
            continue
        has_punct = any(p in s for p in ("。", "、", "，", "．", "！", "？"))
        # 文末句点なしで次行へ折り返されている長めの行（末尾が平仮名・長音・読点・括弧など）
        is_wrapped_cont = (
            idx + 1 < len(col_cells)
            and len(s) >= 14
            and not s.endswith(("。", "！", "？", ".", "!", "?"))
            and ("\u3040" <= s[-1] <= "\u309f" or s[-1] in ("ー", "、", "，", "」", "』", "）", ")"))
        )
        if has_punct or is_wrapped_cont:
            prose_like_count += 1

    return prose_like_count >= 2 and (prose_like_count / len(col_cells)) >= 0.50


def _is_valid_table_block(
    rows_data: List[List[str]],
    global_columns: Sequence[float],
    page_w: int,
    page_h: int,
    allow_two_row_two_col: bool = False,
) -> bool:
    """
    抽出された表候補が、2段組テキストや見開きパンフレットではなく
    実際の表・フォームデータであるかを検証する。
    """
    num_rows = len(rows_data)
    num_cols = len(global_columns)
    if num_rows < 2 or num_cols < 2:
        return False

    # 2列のみの場合は通常 3行以上を要求（偶発的な2列並びを除外）
    if num_cols == 2 and num_rows < 3 and not allow_two_row_two_col:
        return False

    # 非空セルが2列以上ある行の割合を確認
    multi_col_rows = sum(1 for r in rows_data if sum(1 for c in r if c.strip()) >= 2)
    if multi_col_rows < max(2, int(num_rows * 0.6)):
        return False

    # セル内テキストの長さと文末句点率を確認（長文段落の段組を除外）
    non_empty_cells = [c.strip() for r in rows_data for c in r if c.strip()]
    if not non_empty_cells:
        return False

    # 2列の表で左右の列ごとのセル内容を取得
    col0_cells = (
        [r[0].strip() for r in rows_data if len(r) > 0 and r[0].strip()]
        if num_cols == 2
        else []
    )
    col1_cells = (
        [r[1].strip() for r in rows_data if len(r) > 1 and r[1].strip()]
        if num_cols == 2
        else []
    )
    # 片側が短い項目名列である「キー＋説明」型2列表かどうかを判定
    is_key_desc_two_col = (
        num_cols == 2
        and bool(col0_cells)
        and bool(col1_cells)
        and (_is_short_key_column(col0_cells) or _is_short_key_column(col1_cells))
    )

    # 3列以上の実用表や「項目＋説明」型の2列表では説明セルが長くなるため閾値を緩和
    if num_cols >= 3:
        long_char_thresh = 75
        long_ratio_thresh = 0.50
    elif is_key_desc_two_col:
        long_char_thresh = 75
        long_ratio_thresh = 0.55
    else:
        long_char_thresh = 35
        long_ratio_thresh = 0.35
    long_cells = sum(1 for c in non_empty_cells if len(c) > long_char_thresh)
    if long_cells / len(non_empty_cells) > long_ratio_thresh:
        return False

    sentence_cells = sum(
        1 for c in non_empty_cells if c.endswith(("。", "！", "？", ".", "!", "?"))
    )
    if num_cols == 2 and not is_key_desc_two_col and sentence_cells / len(non_empty_cells) > 0.30:
        return False

    # 3列以上でも短いキー列を持たず大半のセルが句点終端文である場合は3段組以上の散文として除外
    if num_cols >= 3 and sentence_cells / len(non_empty_cells) >= 0.60:
        has_short_key_col = any(
            _is_short_key_column(
                [r[c].strip() for r in rows_data if len(r) > c and r[c].strip()]
            )
            for c in range(num_cols)
        )
        if not has_short_key_col:
            return False

    # 左右両方の列が折り返しや句読点を含む散文特徴を持つ場合は、ページ縦横比に関わらず2段組本文とみなす
    if (
        num_cols == 2
        and not is_key_desc_two_col
        and _looks_like_prose_column(col0_cells)
        and _looks_like_prose_column(col1_cells)
    ):
        return False

    # 見開きページ (横長) で 2列がページ左右に大きく分かれており、かつ両列に長文がある場合は2段組とみなす
    if num_cols == 2 and page_w > page_h * 1.2 and not is_key_desc_two_col:
        col_gap = global_columns[1] - global_columns[0]
        both_have_long = any(len(c) > 18 for c in col0_cells) and any(
            len(c) > 18 for c in col1_cells
        )
        if col_gap > page_w * 0.38 and both_have_long:
            return False

    return True


def _recompute_row_group_meta(
    lines: List[Any],
    rg: Dict[str, Any],
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> None:
    """行グループの座標範囲と複数セル表候補フラグを再計算する。"""
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    rg["indices"].sort(key=lambda idx: lines[idx].x)
    cell_idxs = rg["indices"]
    if not cell_idxs:
        rg["min_x"] = 0.0
        rg["max_right"] = 0.0
        rg["min_line_idx"] = 0
        rg["max_line_idx"] = 0
        rg["is_table_cand"] = False
        return

    rg["min_x"] = min(float(lines[c].x) for c in cell_idxs)
    rg["max_right"] = max(float(lines[c].x + lines[c].width) for c in cell_idxs)
    rg["min_line_idx"] = min(cell_idxs)
    rg["max_line_idx"] = max(cell_idxs)

    has_multi_cells = False
    if len(cell_idxs) >= 2:
        # セル間の水平ギャップを確認（0〜6pxの狭ギャップや微小重なりも別セルとして許容）
        narrow_gap_thresh = th.narrow_gap_thresh
        separated_count = 1
        has_wide_pair = False
        prev_right = float(lines[cell_idxs[0]].x) + max(1.0, float(lines[cell_idxs[0]].width))
        prev_width = max(1.0, float(lines[cell_idxs[0]].width))
        for c_idx in cell_idxs[1:]:
            cur_x = float(lines[c_idx].x)
            cur_w = max(1.0, float(lines[c_idx].width))
            cur_right = cur_x + cur_w
            gap = cur_x - prev_right
            overlap = max(0.0, prev_right - cur_x)
            min_w = min(prev_width, cur_w)
            if gap >= narrow_gap_thresh:
                separated_count += 1
                has_wide_pair = True
            elif gap >= -narrow_gap_thresh and overlap < min_w * 0.25:
                separated_count += 1
            if cur_right > prev_right:
                prev_right = cur_right
                prev_width = cur_w

        # 狭ギャップペアのみで2セルに分離された場合、全セルが16文字超の長文途中分割は除外する
        is_narrow_prose_split = (
            not has_wide_pair
            and separated_count >= 2
            and all(len(lines[c].text.strip()) > 16 for c in cell_idxs)
        )

        # 句点を含む長文だらけでないか確認（3列以上の表や、片側が短いキーセルの2列行は説明列の許容幅を広げる）
        total_chars = sum(len(lines[c].text.strip()) for c in cell_idxs)
        has_short_key_cell = any(
            1 <= len(lines[c].text.strip()) <= 18 and "。" not in lines[c].text
            for c in cell_idxs
        )
        prose_len_thresh = (
            80 if (separated_count >= 3 or (separated_count == 2 and has_short_key_cell)) else 40
        )
        total_char_limit = 240 if separated_count >= 3 else 160
        has_long_prose = any(
            len(lines[c].text.strip()) > prose_len_thresh and "。" in lines[c].text
            for c in cell_idxs
        )
        if (
            separated_count >= 2
            and not is_narrow_prose_split
            and not has_long_prose
            and total_chars <= total_char_limit
        ):
            has_multi_cells = True
    rg["is_table_cand"] = has_multi_cells


def _has_adjacent_prose_continuation(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    start_r: int,
    end_r: int,
    col_med_x: float,
    x_align_tol: float,
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> bool:
    """対象区間の直前・直後または区間内の単独行に、同じ左端X付近の文章行が連続しているか判定する。"""
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    max_dy = th.max_dy
    # 区間内の単独行（ピッチ差により表行とYがずれた左本文行）も連続性の証拠とする
    for r_i in range(start_r, end_r):
        rg = row_groups[r_i]
        if len(rg["indices"]) != 1:
            continue
        l = lines[rg["indices"][0]]
        txt = l.text.strip()
        if (
            abs(float(l.x) - col_med_x) <= x_align_tol
            and len(txt) >= 10
            and ("、" in txt or "。" in txt or len(txt) >= 16)
        ):
            return True

    for neighbor_r, ref_r in ((start_r - 1, start_r), (end_r, end_r - 1)):
        if not (0 <= neighbor_r < len(row_groups)):
            continue
        n_rg = row_groups[neighbor_r]
        ref_rg = row_groups[ref_r]
        if n_rg.get("segment_id") != ref_rg.get("segment_id"):
            continue
        if abs(n_rg["cy"] - ref_rg["cy"]) > max_dy:
            continue
        for c_idx in n_rg["indices"]:
            l = lines[c_idx]
            txt = l.text.strip()
            if (
                abs(float(l.x) - col_med_x) <= x_align_tol
                and len(txt) >= 10
                and ("、" in txt or "。" in txt or len(txt) >= 16)
            ):
                return True
    return False


def _collect_aligned_edge_rows(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    start_r: int,
    end_r: int,
    side: str,
    x_align_tol: float,
) -> List[Tuple[int, Any, List[Any]]]:
    """端列（左端または右端）の X 座標が揃う複数セル行のみを抽出する。"""
    cand_rows: List[Tuple[int, Any, List[Any]]] = []
    for r_i in range(start_r, end_r):
        idxs = row_groups[r_i]["indices"]
        if len(idxs) < 2:
            continue
        if side == "left":
            cand_rows.append((r_i, lines[idxs[0]], [lines[i] for i in idxs[1:]]))
        else:
            cand_rows.append((r_i, lines[idxs[-1]], [lines[i] for i in idxs[:-1]]))

    if len(cand_rows) < 2:
        return []

    raw_xs = sorted((float(c.x) for _, c, _ in cand_rows), reverse=(side == "right"))
    anchor_x = next(
        (cx for cx in raw_xs if sum(1 for x in raw_xs if abs(x - cx) <= x_align_tol) >= 2),
        None,
    )
    if anchor_x is None:
        return []

    aligned_rows = [(r_i, c, rest) for r_i, c, rest in cand_rows if abs(float(c.x) - anchor_x) <= x_align_tol]
    return aligned_rows if len(aligned_rows) >= 2 else []


def _check_prose_column_gap_and_rest(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    start_r: int,
    end_r: int,
    side: str,
    aligned_rows: List[Tuple[int, Any, List[Any]]],
    th: TableDetectionThresholds,
) -> Tuple[bool, float, bool]:
    """端列と対向セル群の水平ギャップおよび対向側複数列行の存在を検証する。"""
    edge_cells = [c for _, c, _ in aligned_rows]
    col_max_right = max(float(c.x + c.width) for c in edge_cells)
    col_min_x = min(float(c.x) for c in edge_cells)
    if side == "left":
        gap = min(float(rc.x) for _, _, rest in aligned_rows for rc in rest) - col_max_right
    else:
        gap = col_min_x - max(float(rc.x + rc.width) for _, _, rest in aligned_rows for rc in rest)

    can_allow_touch = side == "left" and len(aligned_rows) >= 3
    min_allowed_gap = th.touch_col_gap if can_allow_touch else th.narrow_col_gap
    is_narrow_gap = gap < th.standard_col_gap
    if gap < min_allowed_gap or (is_narrow_gap and not can_allow_touch):
        return False, gap, is_narrow_gap

    if gap < th.narrow_col_gap:
        for _, c, rest in aligned_rows:
            c_cx = float(c.x) + float(c.width) * 0.5
            min_rc_x = min(float(rc.x) for rc in rest)
            min_rc_cx = min(float(rc.x) + float(rc.width) * 0.5 for rc in rest)
            if float(c.x) >= min_rc_x or c_cx >= min_rc_cx - th.center_margin:
                return False, gap, is_narrow_gap

    if is_narrow_gap:
        multi_rest_rows = sum(1 for _, _, rest in aligned_rows if len(rest) >= 2)
    else:
        multi_rest_rows = 0
        for r_i in range(start_r, end_r):
            idxs = row_groups[r_i]["indices"]
            if len(idxs) < 2:
                continue
            if side == "left":
                non_edge = [lines[i] for i in idxs if float(lines[i].x) >= col_max_right + th.standard_col_gap - 1.0]
            else:
                non_edge = [
                    lines[i] for i in idxs if float(lines[i].x + lines[i].width) <= col_min_x - th.standard_col_gap + 1.0
                ]
            if len(non_edge) >= 2:
                multi_rest_rows += 1
    return multi_rest_rows >= 2, gap, is_narrow_gap


def _matches_prose_text_evidence(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    start_r: int,
    end_r: int,
    side: str,
    aligned_rows: List[Tuple[int, Any, List[Any]]],
    med_x: float,
    x_align_tol: float,
    baseline_thickness: float,
    th: TableDetectionThresholds,
    gap: float,
    is_narrow_gap: bool,
) -> bool:
    """句読点・文字数・折り返し・textblock 分離の観点から独立文章カラムかを判定する。"""
    edge_cells = [c for _, c, _ in aligned_rows]
    texts = [c.text.strip() for c in edge_cells if c.text.strip()]
    if len(texts) < 2:
        return False

    punct_count = sum(1 for t in texts if "、" in t or "。" in t)
    avg_len = sum(len(t) for t in texts) / len(texts)
    max_len = max(len(t) for t in texts)
    if punct_count < 2 and (punct_count == 0 or avg_len < 15.0):
        return False
    if avg_len < 12.0 or max_len < 16:
        return False

    has_adjacent_cont = _has_adjacent_prose_continuation(
        lines, row_groups, start_r, end_r, med_x, x_align_tol, baseline_thickness, th
    )
    sentence_end_chars = ("。", "！", "？", ".", "!", "?")
    has_wrapped_prose = (
        sum(
            1
            for idx, t in enumerate(texts)
            if ("。" in t[:-1]) or (idx + 1 < len(texts) and not t.endswith(sentence_end_chars) and len(t) >= 14)
        )
        >= 2
    )
    edge_tb_ids = {getattr(c, "textblock_id", -1) for c in edge_cells}
    rest_tb_ids = {getattr(rc, "textblock_id", -1) for _, _, rest in aligned_rows for rc in rest}
    disjoint_textblocks = -1 not in edge_tb_ids and -1 not in rest_tb_ids and edge_tb_ids.isdisjoint(rest_tb_ids)
    wide_column_gap = gap >= th.wide_col_gap and avg_len >= 16.0

    if is_narrow_gap:
        punct_ratio = punct_count / len(texts)
        open_end_ratio = sum(1 for t in texts[:-1] if not t.endswith(sentence_end_chars)) / max(1, len(texts) - 1)
        if len(texts) < 3 or punct_count < 2 or punct_ratio < 0.4 or open_end_ratio < 0.5:
            return False
        return has_adjacent_cont or has_wrapped_prose or disjoint_textblocks
    if side == "left":
        return has_adjacent_cont or has_wrapped_prose or disjoint_textblocks or wide_column_gap
    return has_adjacent_cont or (disjoint_textblocks and has_wrapped_prose)


def _is_independent_prose_column(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    start_r: int,
    end_r: int,
    side: str,
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> Tuple[bool, float, float]:
    """
    複数セル行の連続区間において、左端（または右端）の単一列が
    表と並走する独立した文章カラムであるかを判定する。
    戻り値: (判定結果, カラムの代表左端X, 左端揃え許容幅)
    """
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    x_align_tol = th.h_tol
    aligned_rows = _collect_aligned_edge_rows(lines, row_groups, start_r, end_r, side, x_align_tol)
    if not aligned_rows:
        return False, 0.0, 0.0

    ok_gap, gap, is_narrow_gap = _check_prose_column_gap_and_rest(
        lines, row_groups, start_r, end_r, side, aligned_rows, th
    )
    if not ok_gap:
        return False, 0.0, 0.0

    med_x = median(float(c.x) for _, c, _ in aligned_rows)
    if not _matches_prose_text_evidence(
        lines, row_groups, start_r, end_r, side, aligned_rows,
        med_x, x_align_tol, baseline_thickness, th, gap, is_narrow_gap,
    ):
        return False, 0.0, 0.0

    return True, med_x, x_align_tol


def _separate_prose_columns_from_row_groups(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> List[Dict[str, Any]]:
    """
    左右並走レイアウトにおいて、表領域の左端または右端に混入した
    独立文章カラムのセルを行グループから除外し、純粋な表領域のみを残す。
    除外された行は row_groups に含めないことで skip_indices に入れず通常行として保持する。
    """
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    max_y_gap = th.prose_seg_max_y_gap
    n = len(row_groups)
    r_i = 0

    while r_i < n:
        seg_id = row_groups[r_i].get("segment_id")
        start_r = r_i
        end_r = r_i + 1
        while end_r < n:
            if row_groups[end_r].get("segment_id") != seg_id:
                break
            if row_groups[end_r]["cy"] - row_groups[end_r - 1]["cy"] > max_y_gap:
                break
            end_r += 1

        multi_count = sum(1 for k in range(start_r, end_r) if len(row_groups[k]["indices"]) >= 2)
        if multi_count >= 2:
            for side in ("left", "right"):
                is_prose, med_x, align_tol = _is_independent_prose_column(
                    lines, row_groups, start_r, end_r, side, baseline_thickness, th
                )
                if not is_prose:
                    continue

                for k in range(start_r, end_r):
                    idxs = row_groups[k]["indices"]
                    if not idxs:
                        continue
                    target_pos = 0 if side == "left" else -1
                    cand_line = lines[idxs[target_pos]]
                    if abs(float(cand_line.x) - med_x) <= align_tol:
                        idxs.pop(target_pos)
                        _recompute_row_group_meta(lines, row_groups[k], baseline_thickness, th)

        r_i = end_r

    return [rg for rg in row_groups if rg["indices"]]


def _has_vertical_overlap_in_diff_col(l1: Any, l2: Any) -> bool:
    """2つの行が垂直区間で45%以上重なり、かつ水平方向は別列（重複40%未満）か判定する。"""
    y1_top, y1_bot = float(l1.y), float(l1.y + l1.height)
    y2_top, y2_bot = float(l2.y), float(l2.y + l2.height)
    v_overlap = max(0.0, min(y1_bot, y2_bot) - max(y1_top, y2_top))
    min_h = max(1.0, min(float(l1.height), float(l2.height)))
    if v_overlap < min_h * 0.45:
        return False

    x1_left, x1_right = float(l1.x), float(l1.x + l1.width)
    x2_left, x2_right = float(l2.x), float(l2.x + l2.width)
    h_overlap = max(0.0, min(x1_right, x2_right) - max(x1_left, x2_left))
    min_w = max(1.0, min(float(l1.width), float(l2.width)))
    return h_overlap < min_w * 0.40


def _is_same_horizontal_col(l1: Any, l2: Any) -> bool:
    """2つの行が水平方向に40%以上重なり、同じX位置に縦積みされているか判定する。"""
    x1_left, x1_right = float(l1.x), float(l1.x + l1.width)
    x2_left, x2_right = float(l2.x), float(l2.x + l2.width)
    h_overlap = max(0.0, min(x1_right, x2_right) - max(x1_left, x2_left))
    min_w = max(1.0, min(float(l1.width), float(l2.width)))
    return h_overlap >= min_w * 0.40


def _group_lines_into_candidate_rows(
    lines: List[Any],
    eligible_indices: List[int],
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> List[Dict[str, Any]]:
    """対象行をY座標で同じ行にまとめ、複数セル行（表候補行）かを判定して返す。"""
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    y_tol = th.y_tol

    # 多段組（column_id > 0 が複数存在）の場合は、カラム境界を跨いで行グループ化しないようカラム単位でまとめる
    col_buckets: Dict[int, List[int]] = {}
    for idx in eligible_indices:
        cid = int(getattr(lines[idx], "column_id", 0) or 0)
        col_buckets.setdefault(cid, []).append(idx)

    non_zero_cids = [cid for cid in col_buckets if cid > 0]
    use_column_split = len(non_zero_cids) >= 2

    if use_column_split:
        grouped_buckets = [col_buckets[cid] for cid in sorted(col_buckets.keys())]
    else:
        grouped_buckets = [list(eligible_indices)]

    row_groups: List[Dict[str, Any]] = []
    for seg_id, bucket_indices in enumerate(grouped_buckets):
        # 入力順（左列全体→右列全体などの逆戻り順を含む）に依存せず、同一カラム内を (cy, x) 順で同一Y帯へまとめる
        sorted_indices = sorted(
            bucket_indices,
            key=lambda idx: (lines[idx].y + lines[idx].height * 0.5, lines[idx].x),
        )
        bucket_groups: List[Dict[str, Any]] = []
        for idx in sorted_indices:
            l = lines[idx]
            cy = l.y + l.height * 0.5
            same_row = False
            if bucket_groups:
                last_rg = bucket_groups[-1]
                if abs(cy - last_rg["cy"]) <= y_tol:
                    same_row = True
                elif (
                    any(_has_vertical_overlap_in_diff_col(lines[p_idx], l) for p_idx in last_rg["indices"])
                    and not any(_is_same_horizontal_col(lines[p_idx], l) for p_idx in last_rg["indices"])
                ):
                    same_row = True

            if same_row:
                bucket_groups[-1]["indices"].append(idx)
                # 重心Yを更新
                cnt = len(bucket_groups[-1]["indices"])
                bucket_groups[-1]["cy"] = (bucket_groups[-1]["cy"] * (cnt - 1) + cy) / cnt
            else:
                bucket_groups.append({"cy": cy, "indices": [idx], "segment_id": seg_id})
        row_groups.extend(bucket_groups)

    # 各行内のセルをX座標順に並べ、複数セル行かどうかを判定
    for rg in row_groups:
        _recompute_row_group_meta(lines, rg, baseline_thickness, th)

    # 左本文カラム等が表行グループに混入している場合は分離して通常行へ戻す
    return _separate_prose_columns_from_row_groups(lines, row_groups, baseline_thickness, th)


def _build_table_markdown_for_region(
    lines: List[Any],
    region_rows: List[Dict[str, Any]],
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    allow_two_row_two_col: bool = False,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> Optional[str]:
    """表候補の行グループ群に対して列グリッドを構築・検証し、Markdown 表文字列を返す。"""
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    col_intervals = _cluster_column_intervals(lines, region_rows, baseline_thickness, th)
    num_cols = len(col_intervals)
    if num_cols < 2 or num_cols > 12:
        return None

    physical_rows: List[Dict[str, Any]] = []
    for rg in region_rows:
        cells = [""] * num_cols
        for idx in rg["indices"]:
            l = lines[idx]
            c_left = float(l.x)
            c_right = c_left + max(1.0, float(l.width))
            assigned = _assign_cell_to_column(c_left, c_right, col_intervals)
            txt = l.text.strip()
            cells[assigned] = (
                join_two_text_segments(cells[assigned], txt) if cells[assigned] else txt
            )
        physical_rows.append(
            {"cells": cells, "cy": rg["cy"], "is_table_cand": rg["is_table_cand"]}
        )

    rows_data = _merge_wrapped_rows(physical_rows, baseline_thickness, th)
    col_centers = [col[2] for col in col_intervals]

    if not _is_valid_table_block(
        rows_data,
        col_centers,
        page_w,
        page_h,
        allow_two_row_two_col=allow_two_row_two_col,
    ):
        return None

    table_md = format_markdown_table(rows_data, include_separator=True)
    return table_md or None


def _is_table_subheader_row(
    lines: List[Any],
    rg: Dict[str, Any],
    region_min_x: float,
    region_max_right: float,
    ref_row_groups: Sequence[Dict[str, Any]],
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> bool:
    """
    表の途中に挟まった1セル行が、折り返し継続行ではなく
    表内のセクション区切り・全幅結合サブヘッダ行であるかを判定する。
    """
    if rg["is_table_cand"] or len(rg["indices"]) != 1:
        return False

    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)

    l = lines[rg["indices"][0]]
    txt = l.text.strip()
    if not txt or (len(txt) > 50 and "。" in txt):
        return False

    c_left = float(l.x)
    c_width = max(1.0, float(l.width))
    c_right = c_left + c_width
    c_center = c_left + c_width * 0.5
    region_span = max(1.0, region_max_right - region_min_x)
    region_center = (region_min_x + region_max_right) * 0.5

    # 1. 上下の複数セル行において、2つ以上の列セルと水平区間が有意に重複（複数列またぎ）
    ov_thresh = th.narrow_col_gap
    for ref_rg in ref_row_groups:
        if len(ref_rg["indices"]) < 2:
            continue
        overlapped_cols = 0
        for p_idx in ref_rg["indices"]:
            p_l = lines[p_idx]
            p_left = float(p_l.x)
            p_right = p_left + max(1.0, float(p_l.width))
            if min(c_right, p_right) - max(c_left, p_left) > ov_thresh:
                overlapped_cols += 1
        if overlapped_cols >= 2:
            return True

    # 2. 表中央付近に配置され、上下行のどの列の左端とも揃っていない短い1セル行（中央揃えサブヘッダ）
    align_tol = th.subheader_align_tol
    ref_lefts = [float(lines[p_idx].x) for ref_rg in ref_row_groups for p_idx in ref_rg["indices"]]
    is_aligned_to_col = any(abs(c_left - p_x) <= align_tol for p_x in ref_lefts)
    is_centered = abs(c_center - region_center) <= region_span * 0.25
    is_short_label = len(txt) <= 45 and (not txt.endswith("。") or getattr(l, "is_bold_line", False))
    if is_centered and not is_aligned_to_col and is_short_label:
        return True

    # 3. 太字行であり、上下行のどの列の左端とも揃っていない場合
    if getattr(l, "is_bold_line", False) and not is_aligned_to_col and len(txt) <= 45:
        return True

    return False


def _can_bridge_non_table_rows(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    eligible_set: set[int],
    prev_cand_idx: int,
    next_cand_idx: int,
    region_min_x: float,
    region_max_right: float,
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> bool:
    """
    上下の table_cand 行に挟まれた非 table_cand 行群を、
    セル内折り返し行や空セル行として同じ表領域へ取り込めるか判定する。
    """
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    max_y_gap = th.max_dy
    h_tol = th.h_tol
    region_span = max(1.0, region_max_right - region_min_x)
    ref_rows = [row_groups[prev_cand_idx], row_groups[next_cand_idx]]

    for r_i in range(prev_cand_idx, next_cand_idx):
        curr_rg = row_groups[r_i]
        next_rg = row_groups[r_i + 1]

        # 異なるカラムセグメント間は連結しない
        if curr_rg.get("segment_id") != next_rg.get("segment_id"):
            return False

        # 間に見出し・注記・目次などの非対象行が挟まっていれば連結しない
        for line_idx in range(curr_rg["max_line_idx"] + 1, next_rg["min_line_idx"]):
            if line_idx not in eligible_set:
                return False

        # Y ギャップが通常の行間〜表行間を超えていれば連結しない
        if next_rg["cy"] - curr_rg["cy"] > max_y_gap:
            return False

        if r_i > prev_cand_idx:
            # 表内サブヘッダ行が挟まっている場合はそこで表を分割する
            if _is_table_subheader_row(
                lines,
                curr_rg,
                region_min_x,
                region_max_right,
                ref_rows,
                baseline_thickness,
                th,
            ):
                return False

            # 間の非 table_cand 行が表の水平範囲内に収まっているか確認
            if (
                curr_rg["min_x"] < region_min_x - h_tol
                or curr_rg["max_right"] > region_max_right + h_tol
            ):
                return False

            # 表の全幅近くを横断する独立した長文段落は取り込まない
            for c_idx in curr_rg["indices"]:
                if _is_spanning_long_prose(lines[c_idx], region_span):
                    return False

    return True


def _extend_table_region_tail(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    eligible_set: set[int],
    last_cand_r: int,
    region_min_x: float,
    region_max_right: float,
    baseline_thickness: float,
    th: TableDetectionThresholds,
) -> int:
    """表の最終データ行直後の折り返し継続行（最大2行・単一セル）を末尾に取り込んだ end_r を返す。"""
    end_r = last_cand_r + 1
    region_span = max(1.0, region_max_right - region_min_x)
    ref_indices = row_groups[last_cand_r]["indices"]
    for _ in range(2):
        if end_r >= len(row_groups):
            break
        tail_rg = row_groups[end_r]
        prev_rg = row_groups[end_r - 1]
        if (
            tail_rg.get("segment_id") != prev_rg.get("segment_id")
            or tail_rg["is_table_cand"]
            or len(tail_rg["indices"]) != 1
        ):
            break
        if any(idx not in eligible_set for idx in range(prev_rg["max_line_idx"] + 1, tail_rg["min_line_idx"])):
            break
        if tail_rg["cy"] - prev_rg["cy"] > th.tail_max_dy:
            break
        if tail_rg["min_x"] < region_min_x - th.h_tol or tail_rg["max_right"] > region_max_right + th.h_tol:
            break
        if _is_table_subheader_row(
            lines, tail_rg, region_min_x, region_max_right, [row_groups[last_cand_r]], baseline_thickness, th
        ):
            break
        t_line = lines[tail_rg["indices"][0]]
        if _is_spanning_long_prose(t_line, region_span):
            break
        t_left = float(t_line.x)
        t_right = t_left + max(1.0, float(t_line.width))
        if not any(
            min(t_right, float(lines[p_idx].x) + max(1.0, float(lines[p_idx].width))) - max(t_left, float(lines[p_idx].x))
            > 0.0
            for p_idx in ref_indices
        ):
            break
        end_r += 1
    return end_r


def _collect_table_candidate_regions(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    eligible_set: set[int],
    baseline_thickness: float,
    th: TableDetectionThresholds,
) -> List[Tuple[int, int]]:
    """連続する table_cand 行およびブリッジ可能行から表候補区間 (start_r, end_r) のリストを抽出する。"""
    cand_regions: List[Tuple[int, int]] = []
    max_bridge_gap_rows = 3
    r_i = 0
    while r_i < len(row_groups):
        if not row_groups[r_i]["is_table_cand"]:
            r_i += 1
            continue
        start_r = r_i
        region_min_x = row_groups[r_i]["min_x"]
        region_max_right = row_groups[r_i]["max_right"]
        last_cand_r = r_i
        r_i += 1
        while r_i < len(row_groups):
            if row_groups[r_i].get("segment_id") != row_groups[start_r].get("segment_id"):
                break
            if row_groups[r_i]["is_table_cand"]:
                if any(
                    idx not in eligible_set
                    for idx in range(row_groups[r_i - 1]["max_line_idx"] + 1, row_groups[r_i]["min_line_idx"])
                ):
                    break
                region_min_x = min(region_min_x, row_groups[r_i]["min_x"])
                region_max_right = max(region_max_right, row_groups[r_i]["max_right"])
                last_cand_r = r_i
                r_i += 1
                continue
            lookahead_r = next(
                (
                    r_i + off
                    for off in range(1, max_bridge_gap_rows + 1)
                    if r_i + off < len(row_groups)
                    and row_groups[r_i + off].get("segment_id") == row_groups[start_r].get("segment_id")
                    and row_groups[r_i + off]["is_table_cand"]
                ),
                None,
            )
            if lookahead_r is not None and _can_bridge_non_table_rows(
                lines, row_groups, eligible_set, last_cand_r, lookahead_r,
                region_min_x, region_max_right, baseline_thickness, th,
            ):
                region_min_x = min(region_min_x, row_groups[lookahead_r]["min_x"])
                region_max_right = max(region_max_right, row_groups[lookahead_r]["max_right"])
                last_cand_r = lookahead_r
                r_i = lookahead_r + 1
            else:
                break

        end_r = _extend_table_region_tail(
            lines, row_groups, eligible_set, last_cand_r, region_min_x, region_max_right, baseline_thickness, th
        )
        r_i = max(r_i, end_r)
        if sum(1 for k in range(start_r, end_r) if row_groups[k]["is_table_cand"]) >= 2:
            cand_regions.append((start_r, end_r))
    return cand_regions


def _find_split_adjacent_region_indices(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    cand_regions: List[Tuple[int, int]],
    baseline_thickness: float,
    th: TableDetectionThresholds,
) -> set[int]:
    """サブヘッダ等で分割された隣接表ペアのインデックス集合を返す。"""
    split_idxs: set[int] = set()
    for reg_i in range(len(cand_regions) - 1):
        _, prev_end_r = cand_regions[reg_i]
        next_start_r, _ = cand_regions[reg_i + 1]
        if (
            prev_end_r < next_start_r
            and (next_start_r - prev_end_r) <= 2
            and row_groups[prev_end_r - 1].get("segment_id") == row_groups[next_start_r].get("segment_id")
        ):
            prev_cand_rg = row_groups[prev_end_r - 1]
            next_cand_rg = row_groups[next_start_r]
            pair_min_x = min(prev_cand_rg["min_x"], next_cand_rg["min_x"])
            pair_max_r = max(prev_cand_rg["max_right"], next_cand_rg["max_right"])
            if any(
                _is_table_subheader_row(
                    lines, row_groups[mid_r], pair_min_x, pair_max_r,
                    [prev_cand_rg, next_cand_rg], baseline_thickness, th,
                )
                for mid_r in range(prev_end_r, next_start_r)
            ):
                split_idxs.add(reg_i)
                split_idxs.add(reg_i + 1)
    return split_idxs


def _build_page_table_replacements(
    lines: List[Any],
    row_groups: List[Dict[str, Any]],
    cand_regions: List[Tuple[int, int]],
    split_adjacent_region_idxs: set[int],
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    th: TableDetectionThresholds,
    page_img_ctx: Optional[Any],
    assets_dir: Optional[str] = None,
    page_idx: int = 0,
    table_idx_offset: int = 0,
) -> Tuple[Dict[int, str], Dict[int, Tuple[int, int, int, int]], set[int]]:
    """各表候補領域に対して視覚表または座標ベース GFM テーブルを生成し置換マップを構築する。"""
    replace_first_idx: Dict[int, str] = {}
    replace_bbox_by_idx: Dict[int, Tuple[int, int, int, int]] = {}
    skip_indices: set[int] = set()

    for reg_i, (start_r, end_r) in enumerate(cand_regions):
        region_rows = row_groups[start_r:end_r]
        all_region_line_idxs = [idx for rg in region_rows for idx in rg["indices"]]
        table_md: Optional[str] = None
        table_bbox_f: Optional[Tuple[float, float, float, float]] = None

        if page_img_ctx is not None and all_region_line_idxs:
            pad = max(12.0, baseline_thickness * 0.9)
            roi_bbox = (
                max(0.0, min(float(lines[i].x) for i in all_region_line_idxs) - pad),
                max(0.0, min(float(lines[i].y) for i in all_region_line_idxs) - pad),
                min(float(page_w), max(float(lines[i].x + lines[i].width) for i in all_region_line_idxs) + pad),
                min(float(page_h), max(float(lines[i].y + lines[i].height) for i in all_region_line_idxs) + pad),
            )
            from .md_table_visual import extract_visual_table_in_roi

            vis_res = extract_visual_table_in_roi(
                page_img_ctx=page_img_ctx,
                roi_bbox=roi_bbox,
                lines=lines,
                candidate_line_indices=all_region_line_idxs,
                baseline_thickness=baseline_thickness,
                assets_dir=assets_dir,
                page_idx=page_idx,
                table_idx=table_idx_offset + reg_i,
            )
            if vis_res is not None and len(vis_res.matched_line_indices) >= max(2, int(len(all_region_line_idxs) * 0.6)):
                table_md = vis_res.table_text
                table_bbox_f = vis_res.roi_bbox

        if not table_md:
            table_md = _build_table_markdown_for_region(
                lines, region_rows, page_w, page_h, baseline_thickness,
                allow_two_row_two_col=(reg_i in split_adjacent_region_idxs), thresholds=th,
            )
        if not table_md:
            continue

        ux1 = min(float(lines[i].x) for i in all_region_line_idxs)
        uy1 = min(float(lines[i].y) for i in all_region_line_idxs)
        ux2 = max(float(lines[i].x + lines[i].width) for i in all_region_line_idxs)
        uy2 = max(float(lines[i].y + lines[i].height) for i in all_region_line_idxs)
        if table_bbox_f is not None:
            ux1, uy1 = min(ux1, float(table_bbox_f[0])), min(uy1, float(table_bbox_f[1]))
            ux2, uy2 = max(ux2, float(table_bbox_f[2])), max(uy2, float(table_bbox_f[3]))

        first_idx = min(all_region_line_idxs)
        replace_first_idx[first_idx] = table_md
        replace_bbox_by_idx[first_idx] = (int(ux1), int(uy1), max(1, int(ux2 - ux1)), max(1, int(uy2 - uy1)))
        skip_indices.update(idx for idx in all_region_line_idxs if idx != first_idx)

    return replace_first_idx, replace_bbox_by_idx, skip_indices


def detect_and_format_tables_in_page(
    lines: List[Any],
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    page_img_ctx: Optional[Any] = None,
    assets_dir: Optional[str] = None,
    page_idx: int = 0,
    table_idx_offset: int = 0,
) -> List[Any]:
    """
    横書きページの StructuredLine リストから表領域を検出し、
    表に該当する連続行群を table_markdown を持つ代表行1つに置換して返す。
    見出し行・注記行・目次行は表検出の対象外とし、元の相対順序を維持する。
    page_img_ctx が与えられた場合は各表候補の外接矩形 ROI に対し視覚的解析を試行し、
    失敗・棄却時は座標ベース GFM テーブルへフォールバックする。
    """
    if len(lines) < 4:
        return lines

    th = TableDetectionThresholds.from_baseline(baseline_thickness)
    eligible_indices = _filter_table_eligible_indices(lines, require_non_heading=True)
    if len(eligible_indices) < 4:
        return lines

    eligible_set = set(eligible_indices)
    row_groups = _group_lines_into_candidate_rows(lines, eligible_indices, baseline_thickness, th)
    cand_regions = _collect_table_candidate_regions(lines, row_groups, eligible_set, baseline_thickness, th)
    if not cand_regions:
        return lines

    split_adjacent_region_idxs = _find_split_adjacent_region_indices(
        lines, row_groups, cand_regions, baseline_thickness, th
    )
    replace_first_idx, replace_bbox_by_idx, skip_indices = _build_page_table_replacements(
        lines, row_groups, cand_regions, split_adjacent_region_idxs,
        page_w, page_h, baseline_thickness, th, page_img_ctx,
        assets_dir=assets_dir, page_idx=page_idx, table_idx_offset=table_idx_offset,
    )
    if not replace_first_idx:
        return lines

    new_lines: List[Any] = []
    for idx, l in enumerate(lines):
        if idx in skip_indices:
            continue
        if idx in replace_first_idx:
            l.table_markdown = replace_first_idx[idx]
            if idx in replace_bbox_by_idx:
                l.x, l.y, l.width, l.height = replace_bbox_by_idx[idx]
            l.starts_new_para = True
            l.ends_para = True
        new_lines.append(l)
    return new_lines


_RE_TABLE_CAPTION_OR_NOTE_PREFIX = re.compile(
    r"^(?:※|＊|注(?:\s*[0-9０-９]+|[:：・\s)）]|$)|註|出典|出所|参考|資料|↓|↑|←|→|⇒|⇐"
    r"|(?:表|図|写真|グラフ|チャート|リスト|補表|付表|Table|Fig\.?|Figure|Chart)\s*(?:[0-9０-９]+|[:：．.]))",
    re.IGNORECASE,
)

_PLAIN_SUBHEADER_TRAIL_CHARS = ("。", "．", ".", "、", "，", "！", "？", "!", "?", "：", ":")


def _find_table_candidate_heading_indices(
    parsed_lines: List[Any],
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> Dict[int, int]:
    """
    横書きページにおいて、表のヘッダ行等に属するため誤って見出し（heading_level > 0）へ
    昇格した可能性のある行インデックスと元の heading_level の対応を返す。
    単一行見出しや見開き左右2段の見出しを誤って解除しないよう、同一 Y 帯に水平ギャップを
    持って2つ以上のセルが並び、かつ近傍にデータ行候補（通常行を含む複数セル行）が存在する
    場合のみ対象とする。
    """
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    candidate_indices = _filter_table_eligible_indices(parsed_lines)
    if len(candidate_indices) < 4:
        return {}

    # 表検出側と同じ基準で行グループ化・複数セル表候補判定を行う
    row_groups = _group_lines_into_candidate_rows(
        parsed_lines, candidate_indices, baseline_thickness, th
    )
    for rg in row_groups:
        rg["has_normal_cell"] = any(
            parsed_lines[c].heading_level == 0 for c in rg["indices"]
        )

    # 近傍にデータ行候補（heading_level == 0 を含む複数セル行）が存在する複数セル行のみ対象にする
    max_row_gap = th.max_row_gap
    saved_headings: Dict[int, int] = {}
    for i, rg in enumerate(row_groups):
        if not rg["is_table_cand"]:
            continue
        has_nearby_data_row = any(
            j != i
            and other["is_table_cand"]
            and other["has_normal_cell"]
            and abs(other["cy"] - rg["cy"]) <= max_row_gap
            for j, other in enumerate(row_groups)
        )
        if not has_nearby_data_row:
            continue
        for idx in rg["indices"]:
            if parsed_lines[idx].heading_level > 0:
                saved_headings[idx] = parsed_lines[idx].heading_level

    return saved_headings


def _trim_non_overlapping_side_columns(
    parsed_lines: List[Any],
    cell_indices: List[int],
    line_x1: float,
    line_x2: float,
) -> List[int]:
    """
    行グループの両端に混入した、サブヘッダ候補と水平重複しない並走カラム（左本文など）を
    除外し、サブヘッダ直下の表本体に属するセルインデックス群を返す。
    """
    if len(cell_indices) < 3:
        return cell_indices

    trimmed = list(cell_indices)

    # 左端セルがサブヘッダより完全に左にあり、残りが2セル以上ある場合は左並走カラムとみなして除外
    while len(trimmed) >= 3:
        left_line = parsed_lines[trimmed[0]]
        left_x2 = float(left_line.x + left_line.width)
        if left_x2 <= line_x1:
            trimmed.pop(0)
        else:
            break

    # 右端セルがサブヘッダより完全に右にあり、残りにサブヘッダと重なるセルが1つ以上ある場合は右並走カラムを除外
    while len(trimmed) >= 3:
        right_line = parsed_lines[trimmed[-1]]
        right_x1 = float(right_line.x)
        if right_x1 >= line_x2:
            rest = trimmed[:-1]
            has_overlap_in_rest = any(
                min(line_x2, float(parsed_lines[c].x + parsed_lines[c].width))
                > max(line_x1, float(parsed_lines[c].x))
                for c in rest
            )
            if has_overlap_in_rest:
                trimmed.pop()
            else:
                break
        else:
            break

    return trimmed


def _is_continuation_of_previous_paragraph(
    parsed_lines: List[Any],
    idx: int,
    table_cand_line_indices: Set[int],
    baseline_thickness: float,
    max_y_gap: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> bool:
    """
    通常行 idx が、直上の表候補セルではなく同一カラム・同一段落に属する
    本文行の折り返し継続行であるかを判定する。
    """
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    line = parsed_lines[idx]
    line_x1 = float(line.x)
    line_x2 = float(line.x + line.width)
    align_tol = th.para_align_tol

    for j in range(idx - 1, -1, -1):
        prev = parsed_lines[j]
        if prev.is_toc_item or prev.is_toc_chapter:
            continue
        y_gap = float(line.y) - float(prev.y + prev.height)
        if y_gap > max_y_gap:
            break
        if y_gap < -baseline_thickness * 0.3:
            continue
        # 直前の表データ行や見出し・注記は本文段落の継続元ではない
        if j in table_cand_line_indices or prev.heading_level > 0 or prev.is_caption_or_note:
            continue

        prev_x1 = float(prev.x)
        prev_x2 = float(prev.x + prev.width)
        has_x_overlap = min(prev_x2, line_x2) > max(prev_x1, line_x1)
        if not has_x_overlap:
            continue

        same_block = prev.textblock_id >= 0 and prev.textblock_id == line.textblock_id
        same_left_col = abs(prev_x1 - line_x1) <= align_tol
        if not (same_block or same_left_col):
            continue

        prev_text = prev.text.strip()
        if not prev_text:
            continue
        if not prev.ends_para and prev_text[-1] not in SENTENCE_END_CHARS:
            return True
        return False

    return False


def _is_eligible_subheader_line(
    parsed_lines: List[Any],
    idx: int,
    line: Any,
    table_cand_line_indices: Set[int],
    baseline_thickness: float,
    th: TableDetectionThresholds,
) -> Tuple[bool, bool]:
    """サブヘッダ候補行の基本テキスト・見出し保護・継続文チェックを行い、(対象可否, is_plain_line) を返す。"""
    if line.is_toc_item or line.is_toc_chapter or line.speaker_prefix or getattr(line, "table_markdown", ""):
        return False, False

    is_plain_line = not line.is_caption_or_note and line.heading_level == 0 and not line.is_bold_line
    if is_plain_line and line.list_marker:
        return False, is_plain_line

    text = line.text.strip()
    if not text or len(text) > 40 or text.endswith("。"):
        return False, is_plain_line
    if is_plain_line and (len(text) < 2 or len(text) > 30 or text.endswith(_PLAIN_SUBHEADER_TRAIL_CHARS)):
        return False, is_plain_line
    if _RE_TABLE_CAPTION_OR_NOTE_PREFIX.match(text):
        return False, is_plain_line
    if RE_CHAPTER_HEADING.match(text) or RE_SECTION_HEADING.match(text):
        return False, is_plain_line

    if is_plain_line and _is_continuation_of_previous_paragraph(
        parsed_lines, idx, table_cand_line_indices, baseline_thickness, th.subheader_y_gap, th
    ):
        return False, is_plain_line

    thickness = min(line.width, line.height)
    if not line.is_caption_or_note and (
        line.heading_level == 1 or (line.heading_level == 2 and thickness >= th.h2_protect_min_size)
    ):
        return False, is_plain_line
    return True, is_plain_line


def _find_matching_table_span_below(
    parsed_lines: List[Any],
    table_cand_rows: List[Dict[str, Any]],
    line_x1: float,
    line_x2: float,
    line_bottom: float,
    baseline_thickness: float,
    th: TableDetectionThresholds,
) -> Optional[Tuple[List[int], float, float]]:
    """候補行の直下に続く2行以上の表ブロックを検出し、(直下行セル列, union_min_x, union_max_right) を返す。"""
    matched_idx = None
    matched_cells: List[int] = []
    union_min_x = 0.0
    union_max_right = 0.0
    for r_i, rg in enumerate(table_cand_rows):
        rg_top = min(float(parsed_lines[c].y) for c in rg["indices"])
        if rg_top < line_bottom - baseline_thickness * 0.3 or rg_top - line_bottom > th.subheader_y_gap:
            continue
        trimmed = _trim_non_overlapping_side_columns(parsed_lines, rg["indices"], line_x1, line_x2)
        c_min_x = min(float(parsed_lines[c].x) for c in trimmed)
        c_max_right = max(float(parsed_lines[c].x + parsed_lines[c].width) for c in trimmed)
        if min(line_x2, c_max_right) > max(line_x1, c_min_x):
            matched_idx, matched_cells, union_min_x, union_max_right = r_i, trimmed, c_min_x, c_max_right
            break

    if matched_idx is None:
        return None

    prev_cy = table_cand_rows[matched_idx]["cy"]
    following_count = 0
    for other in table_cand_rows[matched_idx + 1 :]:
        if other["cy"] - prev_cy > th.max_row_gap:
            break
        other_cells = _trim_non_overlapping_side_columns(parsed_lines, other["indices"], line_x1, line_x2)
        o_min_x = min(float(parsed_lines[c].x) for c in other_cells)
        o_max_right = max(float(parsed_lines[c].x + parsed_lines[c].width) for c in other_cells)
        if min(o_max_right, union_max_right) >= max(o_min_x, union_min_x) - th.h_tol:
            union_min_x = min(union_min_x, o_min_x)
            union_max_right = max(union_max_right, o_max_right)
            prev_cy = other["cy"]
            following_count += 1

    if following_count < 1:
        return None
    return matched_cells, union_min_x, union_max_right


def _matches_subheader_geometry(
    parsed_lines: List[Any],
    idx: int,
    line: Any,
    is_plain_line: bool,
    matched_cells: List[int],
    union_min_x: float,
    union_max_right: float,
    baseline_thickness: float,
    th: TableDetectionThresholds,
) -> bool:
    """表全体幅への収まり・複数セル重なり・同一Y帯ピア不在の幾何条件を検証する。"""
    line_x1 = float(line.x)
    line_x2 = float(line.x + line.width)
    line_cy = float(line.y + line.height * 0.5)
    table_span = max(1.0, union_max_right - union_min_x)
    left_tol = max(th.h_tol * 0.5, table_span * 0.10) if is_plain_line else max(th.h_tol, table_span * 0.15)
    right_tol = max(th.h_tol, table_span * 0.20, baseline_thickness * 3.0)
    if line_x1 < union_min_x - left_tol or line_x2 > union_max_right + right_tol:
        return False

    if is_plain_line:
        line_cx = (line_x1 + line_x2) * 0.5
        table_cx = (union_min_x + union_max_right) * 0.5
        is_centered = abs(line_cx - table_cx) <= max(th.h_tol, table_span * 0.25)
        is_spanning_left = abs(line_x1 - union_min_x) <= max(th.h_tol, table_span * 0.12) and float(line.width) >= table_span * 0.35
        if not (is_centered or is_spanning_left):
            return False

    if not line.is_caption_or_note and line.heading_level == 0:
        overlapped = sum(
            1
            for c in matched_cells
            if min(line_x2, float(parsed_lines[c].x + parsed_lines[c].width)) > max(line_x1, float(parsed_lines[c].x))
        )
        if overlapped < 2 and (is_plain_line or "タイトル" not in line.line_type):
            return False

    return not any(
        j != idx
        and not other.is_toc_item
        and not other.is_toc_chapter
        and abs((other.y + other.height * 0.5) - line_cy) <= th.y_tol
        and float(other.x) >= union_min_x - th.h_tol
        and float(other.x + other.width) <= union_max_right + th.h_tol
        and min(float(other.x + other.width), union_max_right) > max(float(other.x), union_min_x) + 2.0
        for j, other in enumerate(parsed_lines)
    )


def _find_table_subheader_indices(
    parsed_lines: List[Any],
    baseline_thickness: float,
    thresholds: Optional[TableDetectionThresholds] = None,
) -> List[int]:
    """
    横書き・非目次ページにおいて、表領域の横幅内に収まる独立した1セルのサブヘッダ行
    （色帯・太字・強調行・通常本文扱いの帯見出しなど）が注記（is_caption_or_note）、
    見出し（heading_level > 0）、または通常本文へ分類されたインデックスを検出して返す。
    本来の図表キャプション（「表1 〜」「図2 〜」等）、注記（「※〜」「注：〜」等）、
    直前段落の継続文、および表から離れた大・中見出しは対象外とする。
    """
    th = thresholds or TableDetectionThresholds.from_baseline(baseline_thickness)
    candidate_indices = _filter_table_eligible_indices(parsed_lines)
    if len(candidate_indices) < 2:
        return []

    row_groups = _group_lines_into_candidate_rows(parsed_lines, candidate_indices, baseline_thickness, th)
    table_cand_rows = [rg for rg in row_groups if rg["is_table_cand"]]
    if len(table_cand_rows) < 2:
        return []
    table_cand_line_indices: Set[int] = {c for rg in table_cand_rows for c in rg["indices"]}

    subheader_indices: List[int] = []
    for idx, line in enumerate(parsed_lines):
        eligible, is_plain_line = _is_eligible_subheader_line(
            parsed_lines, idx, line, table_cand_line_indices, baseline_thickness, th
        )
        if not eligible:
            continue

        span = _find_matching_table_span_below(
            parsed_lines,
            table_cand_rows,
            float(line.x),
            float(line.x + line.width),
            float(line.y + line.height),
            baseline_thickness,
            th,
        )
        if span is None:
            continue

        matched_cells, union_min_x, union_max_right = span
        if _matches_subheader_geometry(
            parsed_lines, idx, line, is_plain_line, matched_cells,
            union_min_x, union_max_right, baseline_thickness, th,
        ):
            subheader_indices.append(idx)

    return subheader_indices


def _extract_block_bbox(block: Any) -> Optional[Tuple[float, float, float, float]]:
    """XmlLayoutBlock または (x1, y1, x2, y2) タプルから矩形タプルを取り出す。"""
    if block is None:
        return None
    if hasattr(block, "bbox"):
        bbox = block.bbox
        if isinstance(bbox, (tuple, list)) and len(bbox) == 4:
            return (float(bbox[0]), float(bbox[1]), float(bbox[2]), float(bbox[3]))
    if isinstance(block, (tuple, list)) and len(block) == 4:
        return (float(block[0]), float(block[1]), float(block[2]), float(block[3]))
    return None


def _apply_visual_table_blocks(
    parsed_lines: List[Any],
    table_blocks: Sequence[Any],
    page_img_ctx: Any,
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    assets_dir: Optional[str] = None,
    page_idx: int = 0,
) -> List[Any]:
    """
    XML <BLOCK TYPE="表組"> の各 ROI に対して視覚的解析を優先適用し、
    成功した表領域の行群を table_markdown を持つ代表行へ集約する。
    """
    from .md_table_visual import extract_visual_table_in_roi

    if not parsed_lines or not table_blocks or page_img_ctx is None:
        return parsed_lines

    # 既に TableCenterNet 等で table_markdown 化済みの表領域と大きく重なるブロックは再解析しない
    existing_table_bboxes: List[Tuple[float, float, float, float]] = [
        (float(l.x), float(l.y), float(l.x + l.width), float(l.y + l.height))
        for l in parsed_lines
        if getattr(l, "table_markdown", "")
    ]

    pad = max(8.0, baseline_thickness * 0.5)
    replace_first_idx: Dict[int, str] = {}
    replace_bbox_by_idx: Dict[int, Tuple[int, int, int, int]] = {}
    skip_indices: Set[int] = set()
    used_indices: Set[int] = set()

    for blk_i, block in enumerate(table_blocks):
        bbox = _extract_block_bbox(block)
        if bbox is None:
            continue
        bx1, by1, bx2, by2 = bbox
        b_area = max(1.0, (bx2 - bx1) * (by2 - by1))
        if any(
            (max(0.0, min(bx2, ex2) - max(bx1, ex1)) * max(0.0, min(by2, ey2) - max(by1, ey1))) / b_area >= 0.5
            for ex1, ey1, ex2, ey2 in existing_table_bboxes
        ):
            continue
        roi_bbox = (
            max(0.0, bx1 - pad),
            max(0.0, by1 - pad),
            min(float(page_w), bx2 + pad),
            min(float(page_h), by2 + pad),
        )

        # 未消費かつ表ブロック対象になり得る行インデックスを収集
        cand_indices = [
            idx
            for idx, l in enumerate(parsed_lines)
            if idx not in used_indices
            and not getattr(l, "is_visual_region", False)
            and not l.is_toc_item
            and not l.is_toc_chapter
            and not l.speaker_prefix
            and not getattr(l, "table_markdown", "")
            and l.heading_level != 1
        ]
        if len(cand_indices) < 2:
            continue

        vis_res = extract_visual_table_in_roi(
            page_img_ctx=page_img_ctx,
            roi_bbox=roi_bbox,
            lines=parsed_lines,
            candidate_line_indices=cand_indices,
            baseline_thickness=baseline_thickness,
            assets_dir=assets_dir,
            page_idx=page_idx,
            table_idx=blk_i,
        )
        if vis_res is None or len(vis_res.matched_line_indices) < 2:
            continue

        matched_sorted = sorted(vis_res.matched_line_indices)
        first_idx = matched_sorted[0]
        replace_first_idx[first_idx] = vis_res.table_text
        # 表ブロック・視覚解析ROI・一致行群の和集合を代表行の座標へ反映
        ux1 = min(bx1, vis_res.roi_bbox[0], min(float(parsed_lines[i].x) for i in matched_sorted))
        uy1 = min(by1, vis_res.roi_bbox[1], min(float(parsed_lines[i].y) for i in matched_sorted))
        ux2 = max(
            bx2,
            vis_res.roi_bbox[2],
            max(float(parsed_lines[i].x + parsed_lines[i].width) for i in matched_sorted),
        )
        uy2 = max(
            by2,
            vis_res.roi_bbox[3],
            max(float(parsed_lines[i].y + parsed_lines[i].height) for i in matched_sorted),
        )
        replace_bbox_by_idx[first_idx] = (
            int(ux1),
            int(uy1),
            max(1, int(ux2 - ux1)),
            max(1, int(uy2 - uy1)),
        )
        used_indices.update(matched_sorted)
        for idx in matched_sorted[1:]:
            skip_indices.add(idx)

    if not replace_first_idx:
        return parsed_lines

    new_lines: List[Any] = []
    for idx, line in enumerate(parsed_lines):
        if idx in skip_indices:
            continue
        if idx in replace_first_idx:
            line.table_markdown = replace_first_idx[idx]
            if idx in replace_bbox_by_idx:
                tx, ty, tw, th_box = replace_bbox_by_idx[idx]
                line.x = tx
                line.y = ty
                line.width = tw
                line.height = th_box
            line.heading_level = 0
            line.is_caption_or_note = False
            line.starts_new_para = True
            line.ends_para = True
        new_lines.append(line)
    return new_lines


def detect_and_format_tables_with_guards(
    parsed_lines: List[Any],
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    table_blocks: Optional[Sequence[Any]] = None,
    page_img_ctx: Optional[Any] = None,
    assets_dir: Optional[str] = None,
    page_idx: int = 0,
) -> List[Any]:
    """
    誤昇格された表見出し行の一時解除および表内サブヘッダ行の保護を行った上で
    横書きページの表領域を検出・Markdown表化し、非表行の属性を復元して返す。
    page_img_ctx が与えられた場合は、table_blocks 優先＋座標ベース表候補外接矩形の
    ハイブリッド ROI に対して OpenCV 視覚的表解析を試行し、失敗・棄却時は既存の
    座標ベース GFM テーブルへフォールバックする。
    """
    th = TableDetectionThresholds.from_baseline(baseline_thickness)

    # 表ヘッダ等の複数セル行が誤って見出し昇格された場合は一時解除して表検出に通す
    saved_headings = _find_table_candidate_heading_indices(
        parsed_lines, baseline_thickness, th
    )
    saved_by_obj_id = {
        id(parsed_lines[idx]): h_level
        for idx, h_level in saved_headings.items()
    }
    for idx in saved_headings:
        parsed_lines[idx].heading_level = 0

    # 1. XML <BLOCK TYPE="表組"> の ROI に対する視覚的表解析を優先試行
    if page_img_ctx is not None and table_blocks:
        parsed_lines = _apply_visual_table_blocks(
            parsed_lines,
            table_blocks,
            page_img_ctx,
            page_w,
            page_h,
            baseline_thickness,
            assets_dir=assets_dir,
            page_idx=page_idx,
        )

    # 表直前・表内の1セルサブヘッダ行が注記・見出しへ誤分類された場合を検出し、表検出中は一時保護する
    subheader_indices = _find_table_subheader_indices(
        parsed_lines, baseline_thickness, th
    )
    subheader_obj_ids = {id(parsed_lines[idx]) for idx in subheader_indices}
    for idx in subheader_indices:
        parsed_lines[idx].heading_level = 3

    # 2. 残存行に対して座標ベース表候補検出（page_img_ctx あり時は候補 ROI の視覚解析→GFM フォールバック）
    parsed_lines = detect_and_format_tables_in_page(
        parsed_lines,
        page_w,
        page_h,
        baseline_thickness,
        page_img_ctx=page_img_ctx,
        assets_dir=assets_dir,
        page_idx=page_idx,
        table_idx_offset=len(table_blocks) if table_blocks else 0,
    )

    # 表として採用されなかった行（table_markdown が付与されずに残った行）は見出し階層を復元する
    if saved_by_obj_id:
        for line in parsed_lines:
            if not getattr(line, "table_markdown", "") and id(line) in saved_by_obj_id:
                line.heading_level = saved_by_obj_id[id(line)]

    # 表内サブヘッダ候補は注記・見出しを解除し、表直前の独立した太字行として自然な位置に留める
    if subheader_obj_ids:
        for line in parsed_lines:
            if not getattr(line, "table_markdown", "") and id(line) in subheader_obj_ids:
                line.is_caption_or_note = False
                line.heading_level = 0
                line.is_bold_line = True
                line.starts_new_para = True
                line.ends_para = True

    return parsed_lines
