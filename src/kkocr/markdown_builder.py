"""
PageAutoFlow 文書構造化 Markdown ビルダー (2パス大域解析・TEXTBLOCK/目次辞書統合版)
ndlocr-lite の XML (TEXTBLOCK/BLOCK/LINE 座標・サイズ・属性) とキャプチャ画像 (文字太さ・空白ギャップ) を組み合わせて、
目次ページ構造化、見出し階層 (# / ## / ###)、段落構造、太字強調 (**...**)、対談話者名、
キャプション/注記分離 (> ...) およびページまたぎ結合を高精度に復元する。

XML レイアウト・除外判定は md_layout_utils.py、目次解析・構造化は md_toc_utils.py、
テキスト整形は md_text_utils.py、表検出は md_table_utils.py へ分離し、互換性のため全シンボルを再エクスポートする。
"""
import glob
import os
import re
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
from PIL import Image

from kkocr.builders.markdown_assembler import MarkdownDocumentAssembler
from kkocr.constants import DIR_TEMP_CAPTURES
from kkocr.logger import get_logger
from kkocr.md_layout_utils import (
    DocumentContext,
    PageImageContext,
    PageLayoutBlocks,
    StructuredLine,
    apply_paragraph_boundary,
    compute_ink_map,
    detect_speaker_or_bold_prefix,
    extract_page_layout_blocks,
    extract_raw_structured_lines,
    filter_equation_blocks_and_suppressed_lines,
    is_raw_page_likely_toc,
    normalize_for_match,
)
from kkocr.md_reading_order import (
    assign_regions_to_columns,
    reorder_page_lines,
)
from kkocr.md_table_utils import (
    detect_and_format_tables_in_page as detect_and_format_tables_in_page,
    detect_and_format_tables_with_guards,
)
from kkocr.md_text_utils import (
    NON_SPEAKER_WORDS,
    RE_CHAPTER_HEADING,
    RE_SECTION_HEADING,
    RE_TOC_CLOSING_ITEM,
    RE_TOC_EXPLICIT,
    SENTENCE_END_CHARS as SENTENCE_END_CHARS,
    STRONG_CONTINUATION_END_CHARS as STRONG_CONTINUATION_END_CHARS,
    _clean_unpaired_closing_brackets_in_text as _clean_unpaired_closing_brackets_in_text,
    _deduplicate_heading_text,
    _has_unclosed_brackets as _has_unclosed_brackets,
    _is_non_heading_noise,
    _normalize_cjk_spacing as _normalize_cjk_spacing,
    detect_list_item,
    is_cjk_char as is_cjk_char,
    is_standalone_list_marker,
    join_two_text_segments as join_two_text_segments,
    normalize_markdown_output as normalize_markdown_output,
)
from kkocr.md_toc_utils import (
    group_heading_lines,
    is_toc_page_by_features,
    match_and_repair_with_toc,
    repair_and_merge_textblock_headings_with_toc,
    split_and_clean_toc_line,
    split_and_clean_toc_line as _split_and_clean_toc_line,
    structure_toc_page_lines,
)
from kkocr.output_common import find_matching_image

logger = get_logger("kkocr.markdown_builder")


# ---------------------------------------------------------------------------
# ページ解析ヘルパー (parse_page_xml_and_image の責務分割)
# ---------------------------------------------------------------------------

def _detect_page_orientation(
    raw_lines: List[ET.Element], doc_ctx: Optional[DocumentContext]
) -> bool:
    """ページの縦書き/横書きを LINE 矩形の縦横比から判定する。"""
    vert_count = 0
    horiz_count = 0
    for l_elem in raw_lines:
        w = int(l_elem.get("WIDTH", 0))
        h = int(l_elem.get("HEIGHT", 0))
        if h > w * 1.3:
            vert_count += 1
        elif w > h * 1.3:
            horiz_count += 1
    if (vert_count + horiz_count) > 0:
        return vert_count >= horiz_count
    return doc_ctx.is_mostly_vertical if doc_ctx else True


def _compute_page_baselines(
    parsed_lines: List[StructuredLine], doc_ctx: Optional[DocumentContext]
) -> Tuple[float, float, float]:
    """ページ内の基準フォントサイズ (page_thickness, baseline_thickness) と基準インク濃度を算出する。"""
    thicknesses = [
        min(l.width, l.height)
        for l in parsed_lines
        if not l.is_caption_or_note and not l.is_visual_region
    ]
    page_thickness = float(np.median(thicknesses)) if thicknesses else 26.0
    if doc_ctx and len(thicknesses) < 6:
        baseline_thickness = doc_ctx.doc_baseline_thickness
    elif doc_ctx:
        baseline_thickness = 0.6 * page_thickness + 0.4 * doc_ctx.doc_baseline_thickness
    else:
        baseline_thickness = page_thickness

    inks = [
        l.mean_ink
        for l in parsed_lines
        if l.mean_ink > 0.05 and not l.is_caption_or_note and not l.is_visual_region
    ]
    page_ink = float(np.median(inks)) if inks else 0.16
    if doc_ctx and len(inks) < 6:
        baseline_ink = doc_ctx.doc_baseline_ink
    elif doc_ctx:
        baseline_ink = 0.6 * page_ink + 0.4 * doc_ctx.doc_baseline_ink
    else:
        baseline_ink = page_ink

    return page_thickness, baseline_thickness, baseline_ink


def _compute_page_layout_metrics(
    parsed_lines: List[StructuredLine],
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    is_vertical: bool,
) -> Tuple[
    float,
    float,
    float,
    Dict[int, Tuple[float, float]],
    Counter,
    Dict[int, Tuple[float, float, float]],
]:
    """
    本文領域のページ基準座標 (start, end, line_step)、TEXTBLOCK 単位基準座標、
    および多段組カラム単位基準座標 (`col_bounds[column_id] = (start, end, line_step)`) を算出する。
    """
    text_lines = [l for l in parsed_lines if not l.is_visual_region]
    body_lines = [l for l in text_lines if "タイトル" not in l.line_type and not l.is_caption_or_note]
    if not body_lines:
        body_lines = text_lines

    def _calc_axis_metrics(
        target_lines: List[StructuredLine],
        default_start: float,
        default_end: float,
    ) -> Tuple[float, float, float]:
        if is_vertical:
            top_positions = [l.first_ink_pos for l in target_lines]
            n_start = float(np.percentile(top_positions, 20)) if top_positions else default_start
            bottom_positions = [l.y + l.height for l in target_lines]
            c_end = float(np.percentile(bottom_positions, 85)) if bottom_positions else default_end
            x_diffs = [
                target_lines[i].x - target_lines[i + 1].x
                for i in range(len(target_lines) - 1)
                if target_lines[i].column_id == target_lines[i + 1].column_id
                and target_lines[i].x > target_lines[i + 1].x
            ]
            step = float(np.median(x_diffs)) if x_diffs else baseline_thickness * 1.8
        else:
            left_positions = [l.first_ink_pos for l in target_lines]
            n_start = float(np.percentile(left_positions, 20)) if left_positions else default_start
            right_positions = [l.x + l.width for l in target_lines]
            c_end = float(np.percentile(right_positions, 85)) if right_positions else default_end
            y_diffs = [
                target_lines[i + 1].y - target_lines[i].y
                for i in range(len(target_lines) - 1)
                if target_lines[i].column_id == target_lines[i + 1].column_id
                and target_lines[i + 1].y > target_lines[i].y
            ]
            step = float(np.median(y_diffs)) if y_diffs else baseline_thickness * 1.6
        return n_start, c_end, step

    page_normal_start, page_column_end, normal_line_step = _calc_axis_metrics(
        body_lines,
        default_start=16.0 if is_vertical else 20.0,
        default_end=(page_h * 0.95) if is_vertical else (page_w * 0.90),
    )

    # カラム単位の基準座標 (column_id -> (col_normal_start, col_end, col_line_step))
    col_groups: Dict[int, List[StructuredLine]] = {}
    for l in body_lines:
        col_groups.setdefault(l.column_id, []).append(l)

    col_bounds: Dict[int, Tuple[float, float, float]] = {}
    has_multi_cols = len(col_groups) >= 2
    if has_multi_cols:
        for cid, c_lines in col_groups.items():
            if len(c_lines) >= 2:
                col_bounds[cid] = _calc_axis_metrics(
                    c_lines,
                    default_start=page_normal_start,
                    default_end=page_column_end,
                )
            elif c_lines and c_lines[0].column_bbox is not None:
                cb = c_lines[0].column_bbox
                if is_vertical:
                    col_bounds[cid] = (cb[1], cb[3], normal_line_step)
                else:
                    col_bounds[cid] = (cb[0], cb[2], normal_line_step)

    tb_groups: Dict[int, List[StructuredLine]] = {}
    for l in body_lines:
        if l.textblock_id >= 0:
            tb_groups.setdefault(l.textblock_id, []).append(l)

    tb_total_counts: Counter = Counter(l.textblock_id for l in parsed_lines if l.textblock_id >= 0)

    tb_bounds: Dict[int, Tuple[float, float]] = {}
    for tb_id, tb_lines in tb_groups.items():
        # 多段組で複数カラムを跨ぐ TEXTBLOCK はカラム単位基準を優先するため tb_bounds へ入れない
        tb_col_ids = {l.column_id for l in tb_lines}
        if has_multi_cols and len(tb_col_ids) > 1:
            continue
        if len(tb_lines) >= 3:
            t_start = float(np.percentile([l.first_ink_pos for l in tb_lines], 20))
            if is_vertical:
                t_end = float(np.percentile([l.y + l.height for l in tb_lines], 85))
            else:
                t_end = float(np.percentile([l.x + l.width for l in tb_lines], 85))
            tb_bounds[tb_id] = (t_start, t_end)

    return (
        page_normal_start,
        page_column_end,
        normal_line_step,
        tb_bounds,
        tb_total_counts,
        col_bounds,
    )


def _try_assign_line_heading(
    line: StructuredLine,
    clean_text: str,
    thickness: int,
    is_title_type: bool,
    is_noise_for_heading: bool,
    is_sparse_title_page: bool,
    is_vertical: bool,
    line_len_px: int,
    max_len_px: float,
    page_thickness: float,
    baseline_thickness: float,
    total_lines: int,
    doc_ctx: Optional[DocumentContext],
) -> bool:
    """
    1行の見出し階層（目次辞書照合・章/節パターン・バナー・タイトル型・大文字サイズ）を判定する。
    見出しとして確定し以降の本文処理をスキップすべき場合は True を返す。
    """
    if is_noise_for_heading:
        return False

    # 0. 目次辞書（toc_entries）とのファジー照合による見出し確定 & 相互補正
    if doc_ctx and doc_ctx.has_toc:
        can_match_toc = not (
            total_lines >= 12
            and thickness < max(baseline_thickness * 1.18, 14.0)
            and len(normalize_for_match(clean_text)) <= 6
        )
        if can_match_toc:
            matched_toc = match_and_repair_with_toc(clean_text, doc_ctx.toc_entries)
            if matched_toc is not None:
                norm_c = normalize_for_match(clean_text)
                norm_m = matched_toc.norm_title
                is_short_fragment = len(norm_c) < len(norm_m) * 0.75 and thickness < max(baseline_thickness * 1.5, 20.0)
                if not is_short_fragment:
                    line.text = matched_toc.title
                    line.heading_level = matched_toc.level
                    line.starts_new_para = True
                    line.ends_para = True
                    return True

    is_chapter_pattern = bool(RE_CHAPTER_HEADING.match(clean_text) or RE_TOC_EXPLICIT.match(clean_text))
    is_section_pattern = bool(RE_SECTION_HEADING.match(clean_text))

    # 1. 扉ページ・章見出し・節見出し・セクションバナー
    if is_sparse_title_page and (is_title_type or is_chapter_pattern or total_lines <= 2):
        line.text = clean_text
        line.heading_level = 1
        line.starts_new_para = True
        line.ends_para = True
        return True

    if is_chapter_pattern and line_len_px < max_len_px * 0.72 and len(clean_text) <= 42:
        line.text = clean_text
        line.heading_level = 1
        line.starts_new_para = True
        line.ends_para = True
        return True

    if is_section_pattern and line_len_px < max_len_px * 0.65:
        line.text = clean_text
        line.heading_level = 2
        line.starts_new_para = True
        line.ends_para = True
        return True

    if (
        "●" in clean_text
        and thickness >= 13
        and 4 <= len(clean_text) <= 32
        and not clean_text.endswith("。")
        and not clean_text.startswith("●")
        and bool(re.search(r"[a-zA-Z]{2,}\s*●\s*[ぁ-んァ-ヶ一-龠]", clean_text))
    ):
        line.text = clean_text
        line.heading_level = 2
        line.starts_new_para = True
        line.ends_para = True
        return True

    if is_title_type and len(clean_text) <= 40 and not clean_text.endswith("。"):
        if len(clean_text) <= 2 and thickness < max(baseline_thickness * 1.6, 26.0):
            line.is_bold_line = True
        elif not is_vertical and line.conf < 0.56 and len(clean_text) <= 6 and thickness < max(baseline_thickness * 1.6, 24.0):
            line.is_bold_line = True
        elif total_lines >= 12 and thickness < max(baseline_thickness * 1.18, 14.0):
            line.is_bold_line = True
        else:
            line.text = clean_text
            if doc_ctx and doc_ctx.has_toc:
                line.heading_level = 2 if thickness >= max(baseline_thickness * 1.25, 16.0) else 3
            else:
                line.heading_level = 2 if (thickness >= max(baseline_thickness * 1.20, 15.0) or total_lines < 12) else 3
            line.starts_new_para = True
            line.ends_para = True
            return True

    # 横書きページで TYPE="本文" であっても、基準より顕著に大きい文字サイズは見出し化する
    if (
        not is_vertical
        and not is_title_type
        and total_lines >= 8
        and 3 <= len(clean_text) <= 32
        and not clean_text.endswith("。")
        and line.conf >= 0.55
        and thickness >= max(min(baseline_thickness, page_thickness) * 1.35, 19.0)
    ):
        line.text = clean_text
        line.heading_level = 2 if thickness >= max(baseline_thickness * 1.85, 25.0) else 3
        line.starts_new_para = True
        line.ends_para = True
        return True

    return False


def _merge_standalone_list_markers(parsed_lines: List[StructuredLine]) -> List[StructuredLine]:
    """分断された単独リストマーカー・部分番号行を次行と結合し、リスト項目属性を付与する。"""
    merged_list_lines: List[StructuredLine] = []
    idx_m = 0
    while idx_m < len(parsed_lines):
        curr_l = parsed_lines[idx_m]
        if (
            curr_l.heading_level == 0
            and not curr_l.is_caption_or_note
            and not curr_l.table_markdown
            and not curr_l.is_visual_region
            and not curr_l.speaker_prefix
        ):
            standalone_marker = is_standalone_list_marker(curr_l.text)
            if standalone_marker and idx_m + 1 < len(parsed_lines):
                next_l = parsed_lines[idx_m + 1]
                if (
                    next_l.heading_level == 0
                    and not next_l.is_caption_or_note
                    and not next_l.table_markdown
                    and not next_l.is_visual_region
                    and not next_l.speaker_prefix
                    and not is_standalone_list_marker(next_l.text)
                ):
                    curr_l.text = f"{standalone_marker} {next_l.text.strip()}"
                    curr_l.ends_para = next_l.ends_para
                    curr_l.starts_new_para = True
                    idx_m += 1  # next_l を吸収

            list_info = detect_list_item(curr_l.text)
            if list_info is not None:
                curr_l.list_marker, curr_l.text = list_info
                curr_l.starts_new_para = True
        merged_list_lines.append(curr_l)
        idx_m += 1

    return merged_list_lines


def _load_page_xml_and_ink_map(
    xml_path: str,
    image_path: Optional[str],
    page_img_ctx: Optional[PageImageContext] = None,
) -> Optional[Tuple[ET.Element, int, int, Optional[np.ndarray]]]:
    """段階1: XML と画像を読み込み、PAGE 要素・ページ寸法・インクマップを返す。"""
    try:
        tree = ET.parse(xml_path)
    except Exception as e:
        logger.warning("XML解析エラー (%s): %s", xml_path, e, exc_info=True)
        return None

    root = tree.getroot()
    page_elem = root if str(root.tag).upper() == "PAGE" else root.find(".//PAGE")
    if page_elem is None:
        return None

    page_w = int(page_elem.get("WIDTH", 1600))
    page_h = int(page_elem.get("HEIGHT", 800))

    ink_map: Optional[np.ndarray] = None
    if page_img_ctx is not None:
        ink_map = page_img_ctx.ink_map
    elif image_path and os.path.exists(image_path):
        try:
            with Image.open(image_path) as img:
                ink_map = compute_ink_map(img)
        except Exception as e:
            logger.warning("画像解析エラー (%s): %s", image_path, e, exc_info=True)

    return page_elem, page_w, page_h, ink_map


def _extract_and_order_page_lines(
    page_elem: ET.Element,
    page_w: int,
    page_h: int,
    page_idx: int,
    ink_map: Optional[np.ndarray],
    doc_ctx: Optional[DocumentContext],
    out_layout_blocks: Optional[List[PageLayoutBlocks]] = None,
) -> Optional[Tuple[List[StructuredLine], bool, bool]]:
    """段階2a: 除外領域・数式抑止抽出・生行抽出・読み順ソートおよび横書きページ論理順再配列を行う。"""
    is_toc_candidate = bool(
        (doc_ctx and page_idx in doc_ctx.toc_pages) or is_raw_page_likely_toc(page_elem)
    )
    layout_blocks = extract_page_layout_blocks(
        page_elem, is_toc_candidate=is_toc_candidate
    )
    # 数式ブロック誤爆ガード・二重検出文字化け抑止・孤立式番号吸収を適用
    valid_eq_blocks, suppressed_line_ids = filter_equation_blocks_and_suppressed_lines(
        page_elem, layout_blocks.equation_blocks, page_w, page_h
    )
    layout_blocks.equation_blocks = valid_eq_blocks
    if out_layout_blocks is not None:
        out_layout_blocks.append(layout_blocks)

    raw_lines = page_elem.findall(".//LINE")
    if not raw_lines:
        return None

    is_vertical = _detect_page_orientation(raw_lines, doc_ctx)
    parsed_lines = extract_raw_structured_lines(
        raw_lines=raw_lines,
        line_to_tb=layout_blocks.line_to_tb,
        page_idx=page_idx,
        page_w=page_w,
        page_h=page_h,
        is_vertical=is_vertical,
        is_toc_candidate=is_toc_candidate,
        strict_exclusion_rects=layout_blocks.strict_exclusion_rects,
        header_exclusion_rects=layout_blocks.header_exclusion_rects,
        ink_map=ink_map,
        doc_ctx=doc_ctx,
        suppressed_line_ids=suppressed_line_ids,
    )
    if not parsed_lines:
        return None

    # 読み順 (ORDER) でソートし、横書き・縦書き双方の非目次候補ページへ H-XYCut++ を適用
    parsed_lines.sort(key=lambda item: item.order)
    if not is_toc_candidate:
        obstacle_rects = [
            b.bbox
            for b in (layout_blocks.equation_blocks + layout_blocks.figure_blocks)
        ]
        parsed_lines = reorder_page_lines(
            parsed_lines,
            page_w,
            page_h,
            is_vertical=is_vertical,
            table_blocks=layout_blocks.table_blocks,
            obstacle_rects=obstacle_rects,
        )

    return parsed_lines, is_vertical, is_toc_candidate


def _detect_line_speaker_prefix(
    line: StructuredLine,
    ink_map: Optional[np.ndarray],
    baseline_ink: float,
    is_vertical: bool,
    verified_speakers: Optional[Set[str]],
) -> None:
    """行頭の話者名・太字キーワード＋空白ギャップを検出して行属性へ反映する。"""
    if ink_map is None:
        return
    ih, iw = ink_map.shape
    x1, y1 = max(0, line.x), max(0, line.y)
    x2, y2 = min(iw, line.x + line.width), min(ih, line.y + line.height)
    if x2 <= x1 or y2 <= y1:
        return
    prefix, rest = detect_speaker_or_bold_prefix(
        line.text,
        ink_map[y1:y2, x1:x2],
        line.y if is_vertical else line.x,
        line.height if is_vertical else line.width,
        line.width if is_vertical else line.height,
        baseline_ink,
        is_vertical=is_vertical,
        verified_speakers=verified_speakers,
    )
    if prefix:
        line.speaker_prefix = prefix
        line.text = rest
        line.starts_new_para = True


def _apply_bold_or_h3_emphasis(
    line: StructuredLine,
    is_noise_for_heading: bool,
    line_len_px: int,
    max_len_px: float,
    thickness: int,
    baseline_ink: float,
    baseline_thickness: float,
    tb_cnt: int,
    doc_ctx: Optional[DocumentContext],
) -> bool:
    """行全体のインク濃度から太字強調または小見出し (H3) を判定する。H3 確定時は True を返す。"""
    if line.speaker_prefix or line.mean_ink < max(baseline_ink * 1.85, 0.32):
        return False
    if (
        not is_noise_for_heading
        and 3 <= len(line.text) <= 25
        and line_len_px < max_len_px * 0.6
        and not line.text.endswith("。")
        and tb_cnt <= 2
        and thickness >= max(baseline_thickness * 1.20, 15.0)
        and not (doc_ctx and doc_ctx.has_toc)
    ):
        line.heading_level = 3
        line.starts_new_para = True
        line.ends_para = True
        return True
    if tb_cnt <= 3:
        line.is_bold_line = True
    return False


def _classify_page_line_structures(
    parsed_lines: List[StructuredLine],
    page_w: int,
    page_h: int,
    page_thickness: float,
    baseline_thickness: float,
    baseline_ink: float,
    is_vertical: bool,
    ink_map: Optional[np.ndarray],
    doc_ctx: Optional[DocumentContext],
) -> None:
    """段階2b-3a: レイアウト統計に基づき各行の見出し・話者・太字・段落境界を確定する。"""
    # 扉ページ（章タイトルページ・表紙）かどうかの判定
    is_sparse_title_page = len(parsed_lines) <= 4 and all(
        (l.height if is_vertical else l.width) < (page_h if is_vertical else page_w) * 0.72
        for l in parsed_lines
    )
    (
        page_normal_start,
        page_column_end,
        normal_line_step,
        tb_bounds,
        tb_total_counts,
        col_bounds,
    ) = _compute_page_layout_metrics(parsed_lines, page_w, page_h, baseline_thickness, is_vertical)
    verified_speakers = doc_ctx.verified_speakers if doc_ctx else None

    for i, line in enumerate(parsed_lines):
        if line.is_visual_region or line.is_caption_or_note or line.heading_level > 0:
            line.starts_new_para = True
            line.ends_para = True
            continue

        thickness = min(line.width, line.height)
        is_title_type = "タイトル" in line.line_type
        clean_text = _deduplicate_heading_text(line.text)
        is_noise_for_heading = _is_non_heading_noise(clean_text)

        cur_line_step = normal_line_step
        if line.textblock_id in tb_bounds:
            cur_normal_start, cur_column_end = tb_bounds[line.textblock_id]
            if line.column_id in col_bounds:
                cur_line_step = col_bounds[line.column_id][2]
        elif line.column_id in col_bounds:
            cur_normal_start, cur_column_end, cur_line_step = col_bounds[line.column_id]
        else:
            cur_normal_start = page_normal_start
            cur_column_end = page_column_end

        line_is_vert = line.height > line.width * 1.3
        line_len_px = line.height if line_is_vert else line.width
        max_len_px = (
            (page_column_end if is_vertical else page_h * 0.90)
            if line_is_vert
            else (page_column_end if not is_vertical else page_w * 0.90)
        )

        if _try_assign_line_heading(
            line=line,
            clean_text=clean_text,
            thickness=thickness,
            is_title_type=is_title_type,
            is_noise_for_heading=is_noise_for_heading,
            is_sparse_title_page=is_sparse_title_page,
            is_vertical=is_vertical,
            line_len_px=line_len_px,
            max_len_px=max_len_px,
            page_thickness=page_thickness,
            baseline_thickness=baseline_thickness,
            total_lines=len(parsed_lines),
            doc_ctx=doc_ctx,
        ):
            continue

        _detect_line_speaker_prefix(line, ink_map, baseline_ink, is_vertical, verified_speakers)

        tb_cnt = tb_total_counts.get(line.textblock_id, 1) if line.textblock_id >= 0 else 1
        if _apply_bold_or_h3_emphasis(
            line=line,
            is_noise_for_heading=is_noise_for_heading,
            line_len_px=line_len_px,
            max_len_px=max_len_px,
            thickness=thickness,
            baseline_ink=baseline_ink,
            baseline_thickness=baseline_thickness,
            tb_cnt=tb_cnt,
            doc_ctx=doc_ctx,
        ):
            continue

        prev_line = parsed_lines[i - 1] if i > 0 else None
        apply_paragraph_boundary(
            line=line,
            prev_line=prev_line,
            cur_normal_start=cur_normal_start,
            cur_column_end=cur_column_end,
            normal_line_step=cur_line_step,
            baseline_thickness=baseline_thickness,
            is_vertical=is_vertical,
        )

    if not is_vertical:
        _promote_peer_row_headings(parsed_lines, baseline_thickness)


def _promote_peer_row_headings(
    parsed_lines: List[StructuredLine],
    baseline_thickness: float,
) -> None:
    """
    横書きページで、同一 Y 帯に並ぶ並列カード見出しのうち一部だけ OCR が TYPE="本文" に
    誤分類した行（例: ①②④ が見出しで ③ だけ本文扱い）を、同じ見出しレベルへ昇格させる。
    """
    heading_anchors = [
        l
        for l in parsed_lines
        if l.heading_level in (2, 3) and not l.is_visual_region and not l.table_markdown
    ]
    if not heading_anchors:
        return

    y_tol = max(4.0, baseline_thickness * 0.5)
    for line in parsed_lines:
        if (
            line.heading_level > 0
            or line.is_visual_region
            or line.is_caption_or_note
            or line.table_markdown
            or line.list_marker
        ):
            continue
        clean = (line.text or "").strip()
        if not (2 <= len(clean) <= 32) or clean.endswith("。") or _is_non_heading_noise(clean):
            continue
        thick = min(line.width, line.height)
        for anchor in heading_anchors:
            if abs(line.y - anchor.y) > y_tol:
                continue
            a_thick = min(anchor.width, anchor.height)
            # 同じ Y 帯かつ本文より明確に大きくアンカー見出しに近い高さ（72%以上）なら並列見出しとみなす
            if thick >= max(baseline_thickness * 1.15, a_thick * 0.72):
                line.heading_level = anchor.heading_level
                line.starts_new_para = True
                line.ends_para = True
                break


def _apply_tablecenternet_results(
    parsed_lines: List[StructuredLine],
    xml_path: str,
) -> List[StructuredLine]:
    """
    ndlocr-lite v2.0.0 の TableCenterNet 推定結果（<stem>.tables.json）を適用する。
    セル結合がない表は GFM パイプ記法、セル結合（rowspan/colspan）がある表は HTML <table> を用いる。
    """
    import json

    tables_json_path = str(Path(xml_path).with_suffix(".tables.json"))
    if not os.path.isfile(tables_json_path):
        return parsed_lines

    try:
        with open(tables_json_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
    except Exception as exc:
        logger.debug("tables.json 読み込み失敗 (%s): %s", tables_json_path, exc)
        return parsed_lines

    tables = payload.get("tables") if isinstance(payload, dict) else None
    if not tables:
        return parsed_lines

    current_lines = list(parsed_lines)
    for tbl in tables:
        if not isinstance(tbl, dict) or tbl.get("error"):
            continue
        bbox = tbl.get("layout_bbox")
        if not bbox or len(bbox) != 4:
            continue
        bx1, by1, bx2, by2 = [float(v) for v in bbox]
        has_span = bool(tbl.get("has_span", False))
        md_text = str(tbl.get("markdown") or "").strip()
        html_text = str(tbl.get("html") or "").strip()

        # 合意仕様: 単純表は GFM パイプ記法、セル結合ありは HTML <table> にフォールバック
        if has_span and html_text:
            rendered = html_text
        elif md_text and not md_text.startswith("_"):
            rendered = md_text
        elif html_text:
            rendered = html_text
        else:
            continue

        matched_indices: List[int] = []
        for idx, line in enumerate(current_lines):
            if getattr(line, "is_visual_region", False) or getattr(line, "table_markdown", ""):
                continue
            cx = line.x + line.width * 0.5
            cy = line.y + line.height * 0.5
            if bx1 <= cx <= bx2 and by1 <= cy <= by2:
                matched_indices.append(idx)

        if not matched_indices:
            continue

        # 空・極端に欠落した TableCenterNet 結果（例: num_cells=1 で空セルのみ）を採用せず、
        # 後段の OpenCV 視覚的表解析・座標ベース表検出へフォールバックさせる
        try:
            num_cells = int(tbl.get("num_cells", 0))
        except (TypeError, ValueError):
            num_cells = 0
        plain_rendered = re.sub(r"<[^>]+>", "", rendered)
        plain_rendered = re.sub(r"[\s|:\-]+", "", plain_rendered)
        visible_text_len = len(plain_rendered)
        matched_text_len = sum(
            len(re.sub(r"\s+", "", current_lines[i].text or ""))
            for i in matched_indices
        )
        if visible_text_len == 0 or (num_cells > 0 and num_cells < 2 and len(matched_indices) >= 2):
            logger.debug(
                "TableCenterNet 結果が空または低セル数のためスキップ: num_cells=%s, matched=%d",
                num_cells,
                len(matched_indices),
            )
            continue
        if len(matched_indices) >= 4 and matched_text_len >= 8 and visible_text_len < matched_text_len * 0.25:
            logger.debug(
                "TableCenterNet 結果の文字保持率が低いためスキップ: %d/%d",
                visible_text_len,
                matched_text_len,
            )
            continue

        first_idx = matched_indices[0]
        first_line = current_lines[first_idx]
        matched_set = set(matched_indices)
        table_line = StructuredLine(
            page_idx=first_line.page_idx,
            order=first_line.order,
            text="",
            line_type="表組",
            x=int(bx1),
            y=int(by1),
            width=max(1, int(bx2 - bx1)),
            height=max(1, int(by2 - by1)),
            is_vertical=False,
            conf=first_line.conf,
            textblock_id=first_line.textblock_id,
            column_id=first_line.column_id,
            column_bbox=first_line.column_bbox,
            table_markdown=rendered,
        )

        rebuilt: List[StructuredLine] = []
        for idx, line in enumerate(current_lines):
            if idx == first_idx:
                rebuilt.append(table_line)
            elif idx not in matched_set:
                rebuilt.append(line)
        current_lines = rebuilt

    return current_lines


def _build_html_table_element_grid(
    root: ET.Element,
) -> Tuple[List[List[Optional[ET.Element]]], int, int]:
    """HTML <table> の rowspan/colspan を展開し、各 (row, col) を指すセル要素グリッドを構築する。"""
    tr_elems: List[ET.Element] = []
    for child in list(root):
        tag = str(child.tag).split("}")[-1].lower()
        if tag in ("thead", "tbody", "tfoot"):
            for sub in list(child):
                if str(sub.tag).split("}")[-1].lower() == "tr":
                    tr_elems.append(sub)
        elif tag == "tr":
            tr_elems.append(child)

    occupied: Dict[Tuple[int, int], ET.Element] = {}
    max_cols = 0
    for r_idx, tr in enumerate(tr_elems):
        c_idx = 0
        for cell in list(tr):
            c_tag = str(cell.tag).split("}")[-1].lower()
            if c_tag not in ("th", "td"):
                continue
            while (r_idx, c_idx) in occupied:
                c_idx += 1
            try:
                cs = max(1, min(100, int(cell.attrib.get("colspan", "1"))))
            except (TypeError, ValueError):
                cs = 1
            try:
                rs = max(1, min(100, int(cell.attrib.get("rowspan", "1"))))
            except (TypeError, ValueError):
                rs = 1
            for dr in range(rs):
                for dc in range(cs):
                    occupied[(r_idx + dr, c_idx + dc)] = cell
            c_idx += cs
            if c_idx > max_cols:
                max_cols = c_idx

    num_rows = len(tr_elems)
    grid: List[List[Optional[ET.Element]]] = [
        [occupied.get((r, c)) for c in range(max_cols)] for r in range(num_rows)
    ]
    return grid, num_rows, max_cols


def _axis_index_for_coord(val: float, start: float, end: float, count: int) -> int:
    """座標 val を [start, end] の count 等分区間インデックスへ丸める。"""
    if count <= 1 or end <= start:
        return 0
    ratio = (val - start) / (end - start)
    idx = int(ratio * count)
    return max(0, min(count - 1, idx))


def _resolve_table_grid_axes(
    page_img_ctx: Optional[PageImageContext],
    table_bbox: Tuple[float, float, float, float],
    num_rows: int,
    num_cols: int,
) -> Tuple[Optional[List[float]], Optional[List[float]]]:
    """表領域内の水平・垂直罫線がセル数+1本と一致する場合、その実座標リストを返す。"""
    if page_img_ctx is None:
        return None, None
    try:
        from kkocr.md_table_visual import (
            _crop_and_scale_roi,
            _extract_rule_masks,
            _extract_segments_from_mask,
            _get_page_gray,
            _merge_parallel_segments,
            _prepare_gray_for_lines,
        )

        gray = _get_page_gray(page_img_ctx)
        if gray is None:
            return None, None
        cropped = _crop_and_scale_roi(gray, table_bbox)
        if cropped is None:
            return None, None
        work_gray, roi_int, scale = cropped
        norm_gray, _ = _prepare_gray_for_lines(work_gray)
        bw = max(8.0, 18.0 * scale)
        h_mask, v_mask = _extract_rule_masks(norm_gray, bw)
        h_coords, _ = _merge_parallel_segments(_extract_segments_from_mask(h_mask, "h", bw), "h", 4.0, 6.0)
        v_coords, _ = _merge_parallel_segments(_extract_segments_from_mask(v_mask, "v", bw), "v", 4.0, 6.0)
        inv = 1.0 / scale
        y_axes = [roi_int[1] + y * inv for y in sorted(h_coords)] if len(h_coords) == num_rows + 1 else None
        x_axes = [roi_int[0] + x * inv for x in sorted(v_coords)] if len(v_coords) == num_cols + 1 else None
        return y_axes, x_axes
    except Exception:
        return None, None


def _find_axis_bin(val: float, axes: Optional[List[float]], start: float, end: float, count: int) -> int:
    """実座標軸リストがあればそこから、なければ等分割から区間インデックスを返す。"""
    if axes and len(axes) == count + 1:
        for i in range(count):
            if val < axes[i + 1]:
                return i
        return count - 1
    return _axis_index_for_coord(val, start, end, count)


def _filter_text_covered_figure_regions(
    page_lines: List[StructuredLine],
    pending_regions: List[Any],
) -> List[Any]:
    """
    既に OCR テキスト（見出し・本文行）として構造化済みのカード枠・背景付きテキストボックスが
    kind="figure" として重複切り出しされた場合に pending_regions から除外する。
    数式・化学式・QR・グラフや、文字をほとんど含まない写真・アイコンは保持する。
    """
    if not page_lines or not pending_regions:
        return pending_regions

    text_lines = [
        l
        for l in page_lines
        if not l.is_visual_region and not l.table_markdown and (l.text or "").strip()
    ]
    if not text_lines:
        return pending_regions

    kept: List[Any] = []
    for reg in pending_regions:
        if getattr(reg, "kind", "figure") != "figure" or reg.width <= 0 or reg.height <= 0:
            kept.append(reg)
            continue

        rx1 = float(reg.x)
        ry1 = float(reg.y)
        rx2 = rx1 + float(reg.width)
        ry2 = ry1 + float(reg.height)
        r_area = max(1.0, (rx2 - rx1) * (ry2 - ry1))

        inside_lines = [
            l
            for l in text_lines
            if rx1 <= (float(l.x) + float(l.width) * 0.5) <= rx2
            and ry1 <= (float(l.y) + float(l.height) * 0.5) <= ry2
        ]
        if len(inside_lines) < 3:
            kept.append(reg)
            continue

        total_chars = sum(len((l.text or "").strip()) for l in inside_lines)
        text_area = sum(
            max(0.0, min(float(l.x + l.width), rx2) - max(float(l.x), rx1))
            * max(0.0, min(float(l.y + l.height), ry2) - max(float(l.y), ry1))
            for l in inside_lines
        )
        cov = text_area / r_area

        if (len(inside_lines) >= 4 and total_chars >= 35) or (
            total_chars >= 20 and cov >= 0.25
        ):
            logger.debug(
                "テキスト構造化済みのカード図版を重複除外: bbox=(%d,%d,%d,%d), lines=%d, chars=%d, cov=%.2f",
                reg.x,
                reg.y,
                reg.width,
                reg.height,
                len(inside_lines),
                total_chars,
                cov,
            )
            continue
        kept.append(reg)
    return kept


def _embed_figure_regions_into_html_tables(
    page_lines: List[StructuredLine],
    pending_regions: List[Any],
    page_img_ctx: Optional[PageImageContext] = None,
) -> List[Any]:
    """
    HTML <table> 領域内に中心座標を持つ抽出図版（特に TableCenterNet 出力表内のイラスト）を
    対応する <td>/<th> セルへ <img src="..." alt="..."/> として埋め込み、表外への重複出力を防ぐ。
    """
    if not page_lines or not pending_regions:
        return pending_regions

    consumed_ids: Set[int] = set()
    for line in page_lines:
        md = (getattr(line, "table_markdown", "") or "").strip()
        if not md or not md.lstrip().lower().startswith("<table"):
            continue
        if line.width <= 0 or line.height <= 0:
            continue

        tx1 = float(line.x)
        ty1 = float(line.y)
        tx2 = tx1 + float(line.width)
        ty2 = ty1 + float(line.height)
        tw = max(1.0, tx2 - tx1)
        th = max(1.0, ty2 - ty1)

        inside_figs = [
            reg
            for reg in pending_regions
            if id(reg) not in consumed_ids
            and bool(getattr(reg, "image_path", ""))
            and getattr(reg, "kind", "figure") in ("figure", "chart")
            and reg.width < tw * 0.65
            and reg.height < th * 0.65
            and tx1 <= (reg.x + reg.width * 0.5) <= tx2
            and ty1 <= (reg.y + reg.height * 0.5) <= ty2
        ]
        if not inside_figs:
            continue

        try:
            from kkocr.builders.table_renderer_utils import _sanitize_xml_tag_case

            root = ET.fromstring(_sanitize_xml_tag_case(md))
        except ET.ParseError:
            continue

        grid, num_rows, num_cols = _build_html_table_element_grid(root)
        if num_rows <= 0 or num_cols <= 0:
            continue

        y_axes, x_axes = _resolve_table_grid_axes(page_img_ctx, (tx1, ty1, tx2, ty2), num_rows, num_cols)
        modified = False
        for reg in inside_figs:
            posix_src = Path(reg.image_path).as_posix()
            # 既に同画像がセルへ埋め込み済みなら重複挿入せずに消費だけ行う
            if posix_src in md:
                consumed_ids.add(id(reg))
                continue
            cx = float(reg.x) + float(reg.width) * 0.5
            cy = float(reg.y) + float(reg.height) * 0.5
            r_idx = _find_axis_bin(cy, y_axes, ty1, ty2, num_rows)
            c_idx = _find_axis_bin(cx, x_axes, tx1, tx2, num_cols)
            target_cell = grid[r_idx][c_idx]
            if target_cell is None:
                continue

            has_existing = bool((target_cell.text or "").strip()) or len(list(target_cell)) > 0
            if has_existing:
                if len(list(target_cell)) > 0:
                    last_child = list(target_cell)[-1]
                    last_child.tail = last_child.tail or ""
                br = ET.SubElement(target_cell, "br")
                br.tail = ""
            alt = (getattr(reg, "caption_hint", "") or "").strip() or "図"
            ET.SubElement(target_cell, "img", {"src": posix_src, "alt": alt})
            consumed_ids.add(id(reg))
            modified = True

        if modified:
            line.table_markdown = ET.tostring(root, encoding="unicode", method="xml")

    if not consumed_ids:
        return pending_regions
    return [reg for reg in pending_regions if id(reg) not in consumed_ids]


def _finalize_page_structures(
    parsed_lines: List[StructuredLine],
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    is_vertical: bool,
    is_toc_candidate: bool,
    table_blocks: Optional[Sequence[Any]] = None,
    page_img_ctx: Optional[PageImageContext] = None,
    xml_path: Optional[str] = None,
    assets_dir: Optional[str] = None,
    page_idx: int = 0,
) -> List[StructuredLine]:
    """段階3b: TableCenterNet表結果の適用、横書きページの表領域検出・Markdown表化、および箇条書き項目の構造化を確定する。"""
    if xml_path and not is_toc_candidate:
        parsed_lines = _apply_tablecenternet_results(parsed_lines, xml_path)

    if not is_vertical and not is_toc_candidate:
        eff_table_blocks: List[Any] = list(table_blocks) if table_blocks else []
        if page_img_ctx is not None:
            from kkocr.md_table_rescue import rescue_merged_line_tables

            parsed_lines, rescued_blocks = rescue_merged_line_tables(
                parsed_lines,
                page_img_ctx=page_img_ctx,
                baseline_thickness=baseline_thickness,
                existing_table_blocks=eff_table_blocks,
            )
            if rescued_blocks:
                eff_table_blocks.extend(rescued_blocks)

        parsed_lines = detect_and_format_tables_with_guards(
            parsed_lines,
            page_w,
            page_h,
            baseline_thickness,
            table_blocks=eff_table_blocks or None,
            page_img_ctx=page_img_ctx,
            assets_dir=assets_dir,
            page_idx=page_idx,
        )

    return _merge_standalone_list_markers(parsed_lines)


def parse_page_xml_and_image(
    xml_path: str,
    image_path: Optional[str] = None,
    page_idx: int = 1,
    doc_ctx: Optional[DocumentContext] = None,
    is_pass1: bool = False,
    page_img_ctx: Optional[PageImageContext] = None,
    out_layout_blocks: Optional[List[PageLayoutBlocks]] = None,
    assets_dir: Optional[str] = None,
) -> List[StructuredLine]:
    """
    1ページ分の XML と対応するキャプチャ画像を解析し、StructuredLine のリストを返す。
    doc_ctx（Pass 1 の大域コンテキスト）が渡された場合は、文書全体の基準値・反復柱除外・
    話者辞書・目次辞書を統合して高精度に構造属性を判定する。
    is_pass1=True の場合は Pass 1 軽量モードとして表解析等の重い後段処理をスキップする。
    """
    loaded = _load_page_xml_and_ink_map(xml_path, image_path, page_img_ctx=page_img_ctx)
    if loaded is None:
        return []
    page_elem, page_w, page_h, ink_map = loaded

    local_layout_blocks: List[PageLayoutBlocks] = []
    extracted = _extract_and_order_page_lines(
        page_elem=page_elem,
        page_w=page_w,
        page_h=page_h,
        page_idx=page_idx,
        ink_map=ink_map,
        doc_ctx=doc_ctx,
        out_layout_blocks=local_layout_blocks,
    )
    if out_layout_blocks is not None and local_layout_blocks:
        out_layout_blocks.extend(local_layout_blocks)
    if extracted is None:
        return []
    parsed_lines, is_vertical, is_toc_candidate = extracted
    page_layout_blocks = local_layout_blocks[0] if local_layout_blocks else None

    page_thickness, baseline_thickness, baseline_ink = _compute_page_baselines(parsed_lines, doc_ctx)

    # --- 目次ページ専用構造化処理 (Pass 2 で toc_pages に含まれる場合) ---
    if doc_ctx and page_idx in doc_ctx.toc_pages:
        return structure_toc_page_lines(parsed_lines, doc_ctx)

    # --- 同一 TEXTBLOCK 内の複数行見出し結合 & 縦書き横スライス崩れ修復 (目次辞書活用) ---
    if doc_ctx and doc_ctx.has_toc:
        parsed_lines = repair_and_merge_textblock_headings_with_toc(parsed_lines, doc_ctx)

    _classify_page_line_structures(
        parsed_lines=parsed_lines,
        page_w=page_w,
        page_h=page_h,
        page_thickness=page_thickness,
        baseline_thickness=baseline_thickness,
        baseline_ink=baseline_ink,
        is_vertical=is_vertical,
        ink_map=ink_map,
        doc_ctx=doc_ctx,
    )

    if is_pass1:
        return parsed_lines

    return _finalize_page_structures(
        parsed_lines=parsed_lines,
        page_w=page_w,
        page_h=page_h,
        baseline_thickness=baseline_thickness,
        is_vertical=is_vertical,
        is_toc_candidate=is_toc_candidate,
        table_blocks=page_layout_blocks.table_blocks if page_layout_blocks else None,
        page_img_ctx=page_img_ctx,
        xml_path=xml_path,
        assets_dir=assets_dir,
        page_idx=page_idx,
    )


# ---------------------------------------------------------------------------
# Pass 1 大域コンテキスト構築ヘルパー (build_document_context の責務分割)
# ---------------------------------------------------------------------------

def _collect_single_page_stats(
    lines: List[StructuredLine],
    all_thicknesses: List[float],
    all_inks: List[float],
    edge_text_counts: Counter,
    speaker_counts: Counter,
) -> None:
    """1ページ分のフォント厚・インク濃度・話者候補・端部反復柱候補を集計する。"""
    seen_edge_norms_in_page: Set[str] = set()
    for idx_l, l in enumerate(lines):
        char_sz = min(l.width, l.height)
        if not l.is_caption_or_note:
            all_thicknesses.append(float(char_sz))
            if l.mean_ink > 0.05:
                all_inks.append(l.mean_ink)

        if l.speaker_prefix:
            speaker_counts[l.speaker_prefix] += 1

        # ページの先頭3行・末尾3行、または端の領域にある短文字列（特大サイズを除く）を反復柱候補としてカウント
        is_edge_idx = (idx_l < 3 or idx_l >= len(lines) - 3)
        is_edge_pos = (l.y < 100 or l.x < 120 or l.x + l.width > 1420)
        if (is_edge_idx or is_edge_pos) and len(l.text) <= 30 and char_sz < 30:
            if not RE_CHAPTER_HEADING.match(l.text) and not RE_SECTION_HEADING.match(l.text):
                norm_edge = normalize_for_match(l.text)
                if len(norm_edge) >= 3 and norm_edge not in seen_edge_norms_in_page:
                    seen_edge_norms_in_page.add(norm_edge)
                    edge_text_counts[norm_edge] += 1


def _collect_document_page_stats(
    xml_files: List[str],
    image_dir: Optional[str],
    ctx: DocumentContext,
) -> Tuple[List[Tuple[int, List[StructuredLine]]], Counter, Counter]:
    """全ページ統計収集: Pass 1 解析を実行し、文書基準サイズ・インク濃度・縦横傾向を ctx へ反映する。"""
    all_thicknesses: List[float] = []
    all_inks: List[float] = []
    edge_text_counts: Counter = Counter()
    speaker_counts: Counter = Counter()
    vert_pages = 0
    horiz_pages = 0
    prelim_pages: List[Tuple[int, List[StructuredLine]]] = []

    for page_idx, xml_path in enumerate(xml_files, 1):
        stem = Path(xml_path).stem
        matched_img = find_matching_image(stem, image_dir) if image_dir else None
        img_path = str(matched_img) if matched_img else None

        lines = parse_page_xml_and_image(
            xml_path, img_path, page_idx=page_idx, doc_ctx=None, is_pass1=True
        )
        if not lines:
            continue

        prelim_pages.append((page_idx, lines))
        if lines[0].is_vertical:
            vert_pages += 1
        else:
            horiz_pages += 1

        _collect_single_page_stats(lines, all_thicknesses, all_inks, edge_text_counts, speaker_counts)

    ctx.is_mostly_vertical = vert_pages >= horiz_pages
    if all_thicknesses:
        ctx.doc_baseline_thickness = float(np.median(all_thicknesses))
    if all_inks:
        ctx.doc_baseline_ink = float(np.median(all_inks))

    return prelim_pages, edge_text_counts, speaker_counts


def _detect_running_headers(
    ctx: DocumentContext,
    page_count: int,
    edge_text_counts: Counter,
) -> None:
    """反復柱・ノイズ検出: 3ページ以上で繰り返される端の短文字列をランニングヘッダーへ登録する。"""
    if page_count < 4:
        return
    for norm_txt, cnt in edge_text_counts.items():
        if cnt >= 3:
            ctx.running_headers.add(norm_txt)


def _is_explicit_toc_page(lines: List[StructuredLine]) -> bool:
    """明示的な目次ラベル（「目次」「毛くじ」等）を含むページかを判定する。"""
    return any(
        RE_TOC_EXPLICIT.match(l.text.strip())
        or ("目次" in l.text and len(l.text.strip()) <= 28)
        or ("毛くじ" in l.text and len(l.text.strip()) <= 10)
        for l in lines
    )


def _build_speaker_and_toc_dictionaries(
    ctx: DocumentContext,
    prelim_pages: List[Tuple[int, List[StructuredLine]]],
    speaker_counts: Counter,
    total_xml_count: int,
) -> None:
    """目次・話者辞書構築: 出現頻度に基づく話者辞書登録と目次ページ検出・目次辞書構築を行う。"""
    # 2回以上高信頼度で出現した話者名を「文書内話者辞書」に登録
    for spk, cnt in speaker_counts.items():
        if cnt >= 2 and spk not in NON_SPEAKER_WORDS:
            ctx.verified_speakers.add(spk)

    # 目次（TOC）ページ群の検出（新規の目次開始は前半ページまたは明示的「目次」表記があるページに限定）
    in_toc = False
    max_toc_start_page = max(12, int(total_xml_count * 0.35))
    for page_idx, lines in prelim_pages:
        can_start_toc = (page_idx <= max_toc_start_page) or _is_explicit_toc_page(lines)
        if (in_toc or can_start_toc) and is_toc_page_by_features(lines, is_currently_in_toc=in_toc):
            ctx.toc_pages.add(page_idx)
            in_toc = True
            if any(RE_TOC_CLOSING_ITEM.match(it) for l in lines for it in split_and_clean_toc_line(l.text)):
                in_toc = False
        elif in_toc:
            in_toc = False

    ctx.has_toc = len(ctx.toc_pages) > 0

    # 目次ページが存在する場合は、Pass 2 の本編ページ解析が始まる前に目次辞書 (ctx.toc_entries) を先行構築完了させる
    if ctx.has_toc:
        for page_idx, lines in prelim_pages:
            if page_idx in ctx.toc_pages:
                structure_toc_page_lines(lines, ctx)


def build_document_context(
    xml_files: List[str], image_dir: Optional[str]
) -> DocumentContext:
    """
    Pass 1: 全ページの XML と画像を走査し、文書全体の大域統計・反復柱・話者辞書・目次ページ群を特定する。
    さらに目次ページが存在する場合は Pass 1 の末尾で目次辞書 (`ctx.toc_entries`) を先行構築する。
    """
    ctx = DocumentContext()
    prelim_pages, edge_text_counts, speaker_counts = _collect_document_page_stats(
        xml_files, image_dir, ctx
    )
    _detect_running_headers(ctx, len(prelim_pages), edge_text_counts)
    _build_speaker_and_toc_dictionaries(ctx, prelim_pages, speaker_counts, len(xml_files))
    return ctx


# 後方互換エイリアス
_build_document_context = build_document_context


def _resolve_figure_extractor(
    extract_figures: bool,
    image_dir: Optional[str],
    resolved_assets_dir: Optional[str],
) -> Optional[Any]:
    """非テキスト領域抽出関数を解決する（未利用条件または読込失敗時は None）。"""
    if not (extract_figures and image_dir and resolved_assets_dir):
        return None
    try:
        from kkocr.region_extractor import extract_non_text_regions_from_page

        return extract_non_text_regions_from_page
    except Exception:
        return None


def build_structured_markdown(
    output_dir: str,
    image_dir: Optional[str] = DIR_TEMP_CAPTURES,
    insert_page_delimiter: bool = False,
    merge_paragraphs: bool = True,
    extract_figures: bool = True,
    assets_dir: Optional[str] = None,
) -> str:
    """
    output_dir 内の全 XML ファイルと image_dir のキャプチャ画像を 2パスで解析し、
    構造化された Markdown テキストを生成する。
    extract_figures=True の場合、非テキスト領域（図解・写真・QRコード）を切り出して埋め込み、
    QRコードはデコードした URL リンクを自動付与する。
    """
    xml_files = sorted(glob.glob(os.path.join(output_dir, "*.xml")))
    if not xml_files:
        return ""

    # Pass 1: 文書全体の統計・反復柱・話者辞書・目次ページの特定
    doc_ctx = build_document_context(xml_files, image_dir)

    resolved_assets_dir = assets_dir or (os.path.join(output_dir, "assets") if image_dir else None)
    extract_fn = _resolve_figure_extractor(extract_figures, image_dir, resolved_assets_dir)

    # Pass 2: 全ページの構造化解析（PageImageContext を1ページ1回生成して共有・解放）
    all_pages_data: List[Tuple[int, List[StructuredLine], List[Any]]] = []
    for page_idx, xml_path in enumerate(xml_files, 1):
        stem = Path(xml_path).stem
        matched_img = find_matching_image(stem, image_dir) if image_dir else None
        img_path = str(matched_img) if matched_img else None

        blocks_holder: List[PageLayoutBlocks] = []
        with PageImageContext(img_path) as page_img_ctx:
            page_lines = parse_page_xml_and_image(
                xml_path,
                img_path,
                page_idx=page_idx,
                doc_ctx=doc_ctx,
                is_pass1=False,
                page_img_ctx=page_img_ctx,
                out_layout_blocks=blocks_holder,
                assets_dir=resolved_assets_dir if extract_fn is not None else None,
            )

            confirmed_table_rects: List[Tuple[float, float, float, float]] = [
                (
                    float(l.x),
                    float(l.y),
                    float(l.x + l.width),
                    float(l.y + l.height),
                )
                for l in page_lines
                if l.table_markdown and l.width > 0 and l.height > 0
            ]

            pending_regions: List[Any] = []
            if extract_fn is not None and img_path:
                page_layout_blocks = blocks_holder[0] if blocks_holder else None
                pending_regions = extract_fn(
                    xml_path,
                    img_path,
                    page_idx=page_idx,
                    assets_dir=resolved_assets_dir,
                    page_img_ctx=page_img_ctx,
                    layout_blocks=page_layout_blocks,
                    confirmed_table_rects=confirmed_table_rects,
                )
                if pending_regions and page_lines:
                    pending_regions = _embed_figure_regions_into_html_tables(
                        page_lines, pending_regions, page_img_ctx=page_img_ctx
                    )
                if pending_regions and page_lines:
                    pending_regions = _filter_text_covered_figure_regions(
                        page_lines, pending_regions
                    )
                if pending_regions and page_lines:
                    assign_regions_to_columns(
                        pending_regions,
                        page_lines,
                        is_vertical=page_lines[0].is_vertical,
                    )

        if page_lines or pending_regions:
            all_pages_data.append((page_idx, page_lines, pending_regions))

    if not all_pages_data:
        return ""

    assembler = MarkdownDocumentAssembler(
        insert_page_delimiter=insert_page_delimiter,
        merge_paragraphs=merge_paragraphs,
    )
    for page_idx, page_lines, pending_regions in all_pages_data:
        assembler.append_page(page_idx, page_lines, pending_regions=pending_regions)

    return assembler.build()


def _group_page_headings(
    headings: List[StructuredLine],
    is_sparse_page: bool,
    doc_ctx: Optional[DocumentContext],
) -> List[Dict[str, Any]]:
    """同一 TEXTBLOCK かつ同レベル・近似フォントサイズの見出し行をグループ化する。"""
    raw_groups = group_heading_lines(headings, is_sparse_page, doc_ctx=doc_ctx)
    groups: List[Dict[str, object]] = []
    for g in raw_groups:
        g_text = g.text
        is_toc_matched = g.matched_toc_entry is not None
        max_char_sz = max(min(gl.width, gl.height) for gl in g.lines)
        has_cjk = bool(re.search(r"[ぁ-んァ-ヶ一-龠]", g_text))
        is_bullet_banner = (
            "●" in g_text
            and not g_text.startswith("●")
            and bool(re.search(r"[a-zA-Z]{2,}\s*●\s*[ぁ-んァ-ヶ一-龠]", g_text))
        )

        if is_toc_matched and max_char_sz < 15 and len(normalize_for_match(g_text)) <= 7:
            is_toc_matched = False

        groups.append(
            {
                "text": g_text,
                "level": g.heading_level,
                "char_size": max_char_sz,
                "order": g.order,
                "is_toc_matched": is_toc_matched,
                "is_bullet_banner": is_bullet_banner,
                "has_cjk": has_cjk,
            }
        )

    return groups


def _select_representative_page_heading(
    page_lines: List[StructuredLine],
    doc_ctx: Optional[DocumentContext] = None,
) -> Optional[str]:
    """
    1ページ内の StructuredLine リストから、しおり（TOC）用の最もクリーンで代表的な見出しを1つ選出する。
    """
    headings = [
        l for l in page_lines
        if l.heading_level > 0 and not _is_non_heading_noise(l.text)
    ]
    if not headings:
        return None

    is_sparse_page = len(page_lines) <= 4
    headings.sort(key=lambda h: h.order)
    groups = _group_page_headings(headings, is_sparse_page, doc_ctx)
    if not groups:
        return None

    # 1. 目次辞書にマッチした見出しグループがあれば最優先（文字サイズが大きい順 → 出現順）
    toc_matched_groups = [g for g in groups if g["is_toc_matched"]]
    if toc_matched_groups:
        toc_matched_groups.sort(key=lambda g: (-int(g["char_size"]), int(g["level"]), int(g["order"])))
        return str(toc_matched_groups[0]["text"])

    # 2. ●付きのセクションバナー（"Coffee Machine ●コーヒーマシン" 等）があれば優先
    bullet_groups = [g for g in groups if g["is_bullet_banner"] and g["has_cjk"]]
    if bullet_groups:
        bullet_groups.sort(key=lambda g: (-int(g["char_size"]), int(g["order"])))
        return str(bullet_groups[0]["text"])

    # 3. 見出しレベル (H1->H2->H3) と文字サイズで最良グループを選択
    groups.sort(
        key=lambda g: (
            int(g["level"]),
            0 if g["has_cjk"] else 1,
            1 if (str(g["text"]).startswith("●") or len(str(g["text"])) <= 5) else 0,
            -int(g["char_size"]),
            int(g["order"]),
        )
    )
    best_group = groups[0]

    # 英字ブランド名見出しが同ページにある場合は先頭に付与
    ascii_banners = [
        g for g in groups
        if not g["has_cjk"]
        and int(g["char_size"]) >= max(int(best_group["char_size"]), 24)
        and 3 <= len(str(g["text"])) <= 22
    ]
    if ascii_banners and best_group["has_cjk"]:
        ascii_banners.sort(key=lambda g: (-int(g["char_size"]), int(g["order"])))
        brand = str(ascii_banners[0]["text"])
        jp_title = str(best_group["text"])
        if brand.lower() not in jp_title.lower():
            return f"{brand} {jp_title}"

    return str(best_group["text"])


def extract_page_headings_map(
    output_dir: str,
    image_dir: Optional[str] = DIR_TEMP_CAPTURES,
) -> Dict[int, str]:
    """
    2パス構造化解析の結果を用いて、各ページ番号 (1始まり) に対する代表的な見出しまたは「目次」ラベルを返す。
    サーチャブルPDF (pdf_builder.py) や固定レイアウトEPUB (epub_builder.py) のしおり生成で活用する。
    """
    xml_files = sorted(glob.glob(os.path.join(output_dir, "*.xml")))
    if not xml_files:
        return {}

    doc_ctx = build_document_context(xml_files, image_dir)
    page_map: Dict[int, str] = {}

    for page_idx, xml_path in enumerate(xml_files, 1):
        stem = Path(xml_path).stem
        matched_img = find_matching_image(stem, image_dir) if image_dir else None
        img_path = str(matched_img) if matched_img else None

        page_lines = parse_page_xml_and_image(
            xml_path, img_path, page_idx=page_idx, doc_ctx=doc_ctx
        )
        if not page_lines:
            continue

        if page_idx in doc_ctx.toc_pages:
            page_map[page_idx] = "目次"
            continue

        rep_heading = _select_representative_page_heading(page_lines, doc_ctx=doc_ctx)
        if rep_heading:
            page_map[page_idx] = rep_heading

    return page_map


# 後方互換のための再エクスポートを明示する
__all__ = [
    "_split_and_clean_toc_line",
    "build_document_context",
    "build_structured_markdown",
    "extract_page_headings_map",
    "is_cjk_char",
    "parse_page_xml_and_image",
]
