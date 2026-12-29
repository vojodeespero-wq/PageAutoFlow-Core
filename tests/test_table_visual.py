"""
Phase 3: OpenCV 罫線・色境界＋結合セル複雑表復元（md_table_visual / md_table_utils）のテストスイート。
"""
from __future__ import annotations

import xml.etree.ElementTree as ET
from typing import List, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image

from kkocr.builders.table_renderer_utils import parse_html_table, render_table_to_xhtml
from kkocr.md_layout_utils import PageImageContext, StructuredLine, XmlLayoutBlock
from kkocr.md_table_utils import detect_and_format_tables_with_guards
from kkocr.md_table_visual import (
    MAX_ROI_LONG_SIDE_PX,
    extract_visual_table_in_roi,
)


def _make_line(
    order: int,
    text: str,
    x: int,
    y: int,
    w: int = 80,
    h: int = 20,
    *,
    is_bold: bool = False,
    heading_level: int = 0,
    list_marker: str = "",
) -> StructuredLine:
    """テスト用の横書き StructuredLine を簡易生成する。"""
    return StructuredLine(
        page_idx=0,
        order=order,
        text=text,
        line_type="本文",
        x=x,
        y=y,
        width=w,
        height=h,
        is_vertical=False,
        first_ink_pos=x,
        is_bold_line=is_bold,
        heading_level=heading_level,
        list_marker=list_marker,
    )


def _make_ctx_from_gray(gray: np.ndarray) -> PageImageContext:
    """2D グレースケール配列から PageImageContext を生成する。"""
    pil_img = Image.fromarray(gray.astype(np.uint8), mode="L").convert("RGB")
    return PageImageContext(pil_image=pil_img)


def _draw_grid_lines(
    img: np.ndarray,
    xs: Sequence[int],
    ys: Sequence[int],
    color: int = 0,
    thickness: int = 2,
    skip_v_segments: Sequence[Tuple[int, int]] = (),
    skip_h_segments: Sequence[Tuple[int, int]] = (),
) -> None:
    """
    指定した X/Y グリッド線を描画する。
    skip_v_segments: (row_idx, col_line_idx) の垂直壁を描画しない
    skip_h_segments: (row_line_idx, col_idx) の水平壁を描画しない
    """
    skip_v = set(skip_v_segments)
    skip_h = set(skip_h_segments)
    num_rows = len(ys) - 1
    num_cols = len(xs) - 1

    for r in range(num_rows):
        for c_line in range(len(xs)):
            if (r, c_line) in skip_v:
                continue
            cv2.line(img, (xs[c_line], ys[r]), (xs[c_line], ys[r + 1]), color, thickness)

    for r_line in range(len(ys)):
        for c in range(num_cols):
            if (r_line, c) in skip_h:
                continue
            cv2.line(img, (xs[c], ys[r_line]), (xs[c + 1], ys[r_line]), color, thickness)


def test_simple_grid_table_keeps_gfm_output() -> None:
    """単一スパン・単一ヘッダ・改行なしの格子表は従来通り GFM 出力を維持する。"""
    img = np.full((360, 640), 255, dtype=np.uint8)
    xs = [60, 220, 400, 580]
    ys = [50, 120, 190, 260]
    _draw_grid_lines(img, xs, ys, color=0, thickness=2)

    lines = [
        _make_line(0, "項目", 90, 75, 60, 20),
        _make_line(1, "数量", 260, 75, 60, 20),
        _make_line(2, "金額", 440, 75, 60, 20),
        _make_line(3, "りんご", 90, 145, 70, 20),
        _make_line(4, "10", 270, 145, 40, 20),
        _make_line(5, "1500", 440, 145, 60, 20),
        _make_line(6, "みかん", 90, 215, 70, 20),
        _make_line(7, "20", 270, 215, 40, 20),
        _make_line(8, "2000", 440, 215, 60, 20),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx, (40, 30, 600, 280), lines, list(range(len(lines))), baseline_thickness=20.0
        )

    assert res is not None
    assert res.output_format == "gfm"
    assert res.num_rows == 3
    assert res.num_cols == 3
    assert "<table>" not in res.table_text
    assert "| 項目" in res.table_text
    assert "| りんご" in res.table_text
    assert "| 2000" in res.table_text


def test_colspan_multi_row_header_produces_valid_html() -> None:
    """colspan を持つ多段ヘッダ表が <thead>/<tbody> 付きの整形式 HTML <table> に復元される。"""
    img = np.full((420, 700), 255, dtype=np.uint8)
    xs = [50, 230, 440, 650]
    ys = [40, 110, 180, 250, 320]
    # 行 0 の列 1-2 間垂直壁を欠損 → "2025年度" が colspan=2
    # 列 0 の行 0-1 間水平壁を欠損 → "区分" が rowspan=2
    _draw_grid_lines(
        img,
        xs,
        ys,
        color=0,
        thickness=2,
        skip_v_segments=[(0, 2)],
        skip_h_segments=[(1, 0)],
    )

    lines = [
        _make_line(0, "区分", 100, 100, 60, 20),
        _make_line(1, "2025年度", 380, 65, 110, 20),
        _make_line(2, "売上", 290, 135, 60, 20),
        _make_line(3, "利益", 510, 135, 60, 20),
        _make_line(4, "東日本", 90, 205, 80, 20),
        _make_line(5, "500", 300, 205, 50, 20),
        _make_line(6, "120", 510, 205, 50, 20),
        _make_line(7, "西日本", 90, 275, 80, 20),
        _make_line(8, "420", 300, 275, 50, 20),
        _make_line(9, "95", 510, 275, 50, 20),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx, (30, 20, 670, 340), lines, list(range(len(lines))), baseline_thickness=20.0
        )

    assert res is not None
    assert res.output_format == "html"
    assert res.header_row_count == 2
    assert 'rowspan="2"' in res.table_text
    assert 'colspan="2"' in res.table_text
    assert "<thead>" in res.table_text
    assert "<tbody>" in res.table_text

    # EPUB XHTML 整形式 & table_renderer_utils 互換検証
    root = ET.fromstring(res.table_text)
    assert root.tag == "table"
    parsed = parse_html_table(res.table_text)
    assert parsed is not None
    assert parsed.num_rows == 4
    assert parsed.num_cols == 3
    xhtml = render_table_to_xhtml(parsed)
    ET.fromstring(xhtml)


def test_rowspan_merged_body_table() -> None:
    """データ部に rowspan=2 を含む結合セル表を HTML <table> として復元する。"""
    img = np.full((420, 660), 255, dtype=np.uint8)
    xs = [50, 220, 420, 610]
    ys = [40, 110, 180, 250, 320]
    # 列 0 の行 1-2 間水平壁を欠損 → "食品" が rowspan=2
    _draw_grid_lines(img, xs, ys, color=0, thickness=2, skip_h_segments=[(2, 0)])

    lines = [
        _make_line(0, "分類", 95, 65, 60, 20),
        _make_line(1, "品目", 280, 65, 60, 20),
        _make_line(2, "価格", 480, 65, 60, 20),
        _make_line(3, "食品", 95, 170, 60, 20),
        _make_line(4, "パン", 280, 135, 60, 20),
        _make_line(5, "200", 480, 135, 50, 20),
        _make_line(6, "牛乳", 280, 205, 60, 20),
        _make_line(7, "180", 480, 205, 50, 20),
        _make_line(8, "雑貨", 95, 275, 60, 20),
        _make_line(9, "石鹸", 280, 275, 60, 20),
        _make_line(10, "300", 480, 275, 50, 20),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx, (30, 20, 630, 340), lines, list(range(len(lines))), baseline_thickness=20.0
        )

    assert res is not None
    assert res.output_format == "html"
    assert '<td rowspan="2">食品</td>' in res.table_text
    parsed = parse_html_table(res.table_text)
    assert parsed is not None
    assert parsed.num_rows == 4
    assert parsed.num_cols == 3


def test_faded_line_triggers_non_rect_guard_and_repairs_to_valid_rectangles() -> None:
    """かすれ罫線により L 字型誤連結が起きた際、非矩形ガードが被覆率最大の壁を復活させ有効矩形へ修復する。"""
    img = np.full((380, 620), 255, dtype=np.uint8)
    xs = [50, 230, 410, 570]
    ys = [40, 120, 200, 280]
    # (1,0)-(1,1) の垂直壁を完全欠損させ、さらに (1,0)-(2,0) の水平壁を 45% だけ描画（かすれ線）
    # → 初期閾値 0.60 未満で {(1,0), (1,1), (2,0)} の L 字型が発生 → かすれ壁を復活して矩形修復
    _draw_grid_lines(
        img,
        xs,
        ys,
        color=0,
        thickness=2,
        skip_v_segments=[(1, 1)],
        skip_h_segments=[(2, 0)],
    )
    # かすれ水平壁（長さ 45% 程度、被覆率 ~0.45 > 0.0）
    cv2.line(img, (xs[0] + 10, ys[2]), (xs[0] + 90, ys[2]), 0, 2)

    lines = [
        _make_line(0, "A", 110, 70, 40, 20),
        _make_line(1, "B", 300, 70, 40, 20),
        _make_line(2, "C", 470, 70, 40, 20),
        _make_line(3, "横結合", 200, 150, 80, 20),
        _make_line(4, "D", 470, 150, 40, 20),
        _make_line(5, "E", 110, 230, 40, 20),
        _make_line(6, "F", 300, 230, 40, 20),
        _make_line(7, "G", 470, 230, 40, 20),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx, (30, 20, 590, 300), lines, list(range(len(lines))), baseline_thickness=20.0
        )

    assert res is not None
    assert res.repaired_non_rect_count >= 1
    # 全セルの面積和が R * C に完全一致すること（L字や重なりなし）
    total_area = sum(c.rowspan * c.colspan for c in res.cells)
    assert total_area == res.num_rows * res.num_cols
    assert 'colspan="2"' in res.table_text
    ET.fromstring(res.table_text)


def test_three_line_semi_ruled_table_completes_virtual_columns() -> None:
    """水平線3本のみ（垂直線0本）の三線表でテキスト列間ガターから仮想垂直線を補完する。"""
    img = np.full((340, 640), 255, dtype=np.uint8)
    # 三線表: 上罫線・ヘッダ下罫線・下罫線のみ
    for y in (50, 110, 250):
        cv2.line(img, (50, y), (590, y), 0, 2)

    lines = [
        _make_line(0, "手法", 70, 70, 80, 20),
        _make_line(1, "精度", 270, 70, 70, 20),
        _make_line(2, "速度", 460, 70, 70, 20),
        _make_line(3, "従来法", 70, 135, 90, 20),
        _make_line(4, "82.1%", 270, 135, 80, 20),
        _make_line(5, "15ms", 460, 135, 70, 20),
        _make_line(6, "提案法", 70, 195, 90, 20),
        _make_line(7, "94.5%", 270, 195, 80, 20),
        _make_line(8, "12ms", 460, 195, 70, 20),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx, (30, 30, 610, 270), lines, list(range(len(lines))), baseline_thickness=20.0
        )

    assert res is not None
    assert res.is_semi_ruled is True
    assert res.num_cols == 3
    assert "手法" in res.table_text
    assert "提案法" in res.table_text
    assert "94.5%" in res.table_text


def test_zebra_color_band_table_without_ruled_lines() -> None:
    """罫線なしの色帯ヘッダ＋交互縞（Zebra striping）表を Sobel 勾配境界から復元する。"""
    img = np.full((360, 640), 255, dtype=np.uint8)
    # ヘッダ色帯（濃灰: 170）、データ行1（白: 255）、データ行2（薄灰: 225）、データ行3（白: 255）
    img[50:115, 50:590] = 170
    img[115:180, 50:590] = 255
    img[180:245, 50:590] = 225
    img[245:310, 50:590] = 255

    lines = [
        _make_line(0, "都市", 80, 72, 70, 20),
        _make_line(1, "気温", 280, 72, 70, 20),
        _make_line(2, "天気", 460, 72, 70, 20),
        _make_line(3, "東京", 80, 137, 70, 20),
        _make_line(4, "24C", 280, 137, 60, 20),
        _make_line(5, "晴れ", 460, 137, 70, 20),
        _make_line(6, "大阪", 80, 202, 70, 20),
        _make_line(7, "26C", 280, 202, 60, 20),
        _make_line(8, "くもり", 460, 202, 80, 20),
        _make_line(9, "札幌", 80, 267, 70, 20),
        _make_line(10, "18C", 280, 267, 60, 20),
        _make_line(11, "雨", 460, 267, 50, 20),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx, (30, 30, 610, 330), lines, list(range(len(lines))), baseline_thickness=20.0
        )

    assert res is not None
    assert res.num_rows == 4
    assert res.num_cols == 3
    assert res.output_format == "gfm"
    assert "東京" in res.table_text
    assert "大阪" in res.table_text
    assert "札幌" in res.table_text


def test_dark_mode_inverted_table_with_colspan() -> None:
    """ダークモード（暗背景＋白罫線）の結合セル表を反転処理して復元する。"""
    img = np.full((360, 640), 22, dtype=np.uint8)
    xs = [50, 230, 410, 590]
    ys = [40, 110, 180, 250]
    # 行 0 の列 1-2 間を結合
    _draw_grid_lines(img, xs, ys, color=235, thickness=2, skip_v_segments=[(0, 2)])

    lines = [
        _make_line(0, "キー", 100, 65, 60, 20),
        _make_line(1, "測定値", 360, 65, 90, 20),
        _make_line(2, "CPU", 100, 135, 60, 20),
        _make_line(3, "35%", 290, 135, 60, 20),
        _make_line(4, "42%", 470, 135, 60, 20),
        _make_line(5, "MEM", 100, 205, 60, 20),
        _make_line(6, "60%", 290, 205, 60, 20),
        _make_line(7, "64%", 470, 205, 60, 20),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx, (30, 20, 610, 270), lines, list(range(len(lines))), baseline_thickness=20.0
        )

    assert res is not None
    assert res.output_format == "html"
    assert 'colspan="2"' in res.table_text
    assert "測定値" in res.table_text
    assert "64%" in res.table_text


def test_8k_roi_scale_cap_and_coordinate_inverse_mapping() -> None:
    """長辺が 2400px を超える高解像度 ROI でもリサイズ解析→元座標逆変換で正確に復元する。"""
    # 4800 x 1600 の巨大 ROI を含む画像
    img = np.full((1700, 4900), 255, dtype=np.uint8)
    xs = [200, 1700, 3200, 4700]
    ys = [200, 650, 1100, 1550]
    _draw_grid_lines(img, xs, ys, color=0, thickness=6, skip_v_segments=[(0, 2)])

    lines = [
        _make_line(0, "ID", 700, 380, 200, 70),
        _make_line(1, "統合ヘッダ", 2900, 380, 500, 70),
        _make_line(2, "001", 700, 830, 200, 70),
        _make_line(3, "甲", 2300, 830, 150, 70),
        _make_line(4, "乙", 3800, 830, 150, 70),
        _make_line(5, "002", 700, 1280, 200, 70),
        _make_line(6, "丙", 2300, 1280, 150, 70),
        _make_line(7, "丁", 3800, 1280, 150, 70),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx, (50, 50, 4850, 1650), lines, list(range(len(lines))), baseline_thickness=70.0
        )

    assert res is not None
    assert res.used_scale <= MAX_ROI_LONG_SIDE_PX / 4800.0 + 1e-6
    assert res.used_scale < 1.0
    assert res.output_format == "html"
    assert 'colspan="2"' in res.table_text
    assert "統合ヘッダ" in res.table_text
    assert "丁" in res.table_text


def test_cell_explicit_line_break_and_html_escape_xhtml_compatible() -> None:
    """セル内箇条書き改行は <br/> で出力され、特殊文字は html.escape されて XHTML 整形式になる。"""
    img = np.full((360, 640), 255, dtype=np.uint8)
    xs = [50, 250, 590]
    ys = [40, 110, 250]
    _draw_grid_lines(img, xs, ys, color=0, thickness=2)

    lines = [
        _make_line(0, "項目", 100, 65, 60, 20),
        _make_line(1, "説明 & <詳細>", 320, 65, 160, 20),
        _make_line(2, "要件A", 100, 160, 70, 20),
        _make_line(3, "・条件1 <alpha>", 280, 130, 180, 20),
        _make_line(4, "・条件2 & \"beta\"", 280, 185, 190, 20),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx, (30, 20, 610, 270), lines, list(range(len(lines))), baseline_thickness=20.0
        )

    assert res is not None
    assert res.output_format == "html"
    assert "<br/>" in res.table_text
    assert "&amp;" in res.table_text
    assert "&lt;alpha&gt;" in res.table_text
    ET.fromstring(res.table_text)
    parsed = parse_html_table(res.table_text)
    assert parsed is not None
    assert "・条件1 <alpha>\n・条件2 & \"beta\"" in parsed.rows[1].cells[1].text


def test_detect_and_format_tables_with_guards_hybrid_and_fallback() -> None:
    """
    detect_and_format_tables_with_guards のハイブリッド ROI 統合を検証:
    1) table_blocks + page_img_ctx で結合セル表を HTML <table> 化
    2) 罫線なしの白紙画像時は既存の座標ベース GFM テーブルへ安全フォールバック
    """
    # --- ケース 1: table_blocks 優先 ROI ---
    img = np.full((420, 700), 255, dtype=np.uint8)
    xs = [50, 230, 440, 650]
    ys = [60, 130, 200, 270]
    _draw_grid_lines(img, xs, ys, color=0, thickness=2, skip_v_segments=[(0, 2)])

    lines_with_block: List[StructuredLine] = [
        _make_line(0, "表の前にある通常の段落文です。", 50, 15, 320, 20),
        _make_line(1, "項目", 100, 85, 60, 20),
        _make_line(2, "合計実績", 380, 85, 110, 20),
        _make_line(3, "製品A", 100, 155, 70, 20),
        _make_line(4, "100", 300, 155, 50, 20),
        _make_line(5, "200", 510, 155, 50, 20),
        _make_line(6, "製品B", 100, 225, 70, 20),
        _make_line(7, "150", 300, 225, 50, 20),
        _make_line(8, "250", 510, 225, 50, 20),
    ]
    tb = XmlLayoutBlock(block_type="表組", kind="table", x=50, y=60, width=600, height=210)

    with _make_ctx_from_gray(img) as ctx:
        out = detect_and_format_tables_with_guards(
            lines_with_block,
            page_w=700,
            page_h=420,
            baseline_thickness=20.0,
            table_blocks=[tb],
            page_img_ctx=ctx,
        )

    table_lines = [l for l in out if l.table_markdown]
    assert len(table_lines) == 1
    assert 'colspan="2"' in table_lines[0].table_markdown
    assert "<table>" in table_lines[0].table_markdown
    assert any("通常の段落文" in l.text for l in out if not l.table_markdown)

    # --- ケース 2: 罫線なし白紙画像では既存の座標ベース GFM テーブルへフォールバック ---
    blank_img = np.full((420, 700), 255, dtype=np.uint8)
    lines_fallback: List[StructuredLine] = [
        _make_line(0, "名称", 60, 80, 80, 20),
        _make_line(1, "値1", 260, 80, 60, 20),
        _make_line(2, "値2", 460, 80, 60, 20),
        _make_line(3, "項目1", 60, 125, 80, 20),
        _make_line(4, "10", 260, 125, 50, 20),
        _make_line(5, "20", 460, 125, 50, 20),
        _make_line(6, "項目2", 60, 170, 80, 20),
        _make_line(7, "30", 260, 170, 50, 20),
        _make_line(8, "40", 460, 170, 50, 20),
    ]

    with _make_ctx_from_gray(blank_img) as blank_ctx:
        out_fb = detect_and_format_tables_with_guards(
            lines_fallback,
            page_w=700,
            page_h=420,
            baseline_thickness=20.0,
            table_blocks=[],
            page_img_ctx=blank_ctx,
        )

    fb_tables = [l for l in out_fb if l.table_markdown]
    assert len(fb_tables) == 1
    assert "| 名称" in fb_tables[0].table_markdown
    assert "<table>" not in fb_tables[0].table_markdown

    # --- ケース 3: table_blocks=None でも座標ベース候補 ROI から視覚的解析で結合セル復元 ---
    img_coord = np.full((420, 660), 255, dtype=np.uint8)
    xs3 = [50, 220, 420, 610]
    ys3 = [40, 110, 180, 250, 320]
    _draw_grid_lines(img_coord, xs3, ys3, color=0, thickness=2, skip_h_segments=[(2, 0)])

    lines_coord: List[StructuredLine] = [
        _make_line(0, "分類", 95, 65, 60, 20),
        _make_line(1, "品目", 280, 65, 60, 20),
        _make_line(2, "価格", 480, 65, 60, 20),
        _make_line(3, "食品", 95, 135, 60, 20),
        _make_line(4, "パン", 280, 135, 60, 20),
        _make_line(5, "200", 480, 135, 50, 20),
        _make_line(6, "牛乳", 280, 205, 60, 20),
        _make_line(7, "180", 480, 205, 50, 20),
        _make_line(8, "雑貨", 95, 275, 60, 20),
        _make_line(9, "石鹸", 280, 275, 60, 20),
        _make_line(10, "300", 480, 275, 50, 20),
    ]

    with _make_ctx_from_gray(img_coord) as ctx_coord:
        out_coord = detect_and_format_tables_with_guards(
            lines_coord,
            page_w=660,
            page_h=420,
            baseline_thickness=20.0,
            table_blocks=None,
            page_img_ctx=ctx_coord,
        )

    coord_tables = [l for l in out_coord if l.table_markdown]
    assert len(coord_tables) == 1
    assert '<td rowspan="2">食品</td>' in coord_tables[0].table_markdown


def test_colored_header_with_white_text_no_spurious_cell_splits():
    """
    濃い色帯ヘッダ＋白抜きセンタリング文字の表で、adaptiveThreshold の偽垂直エッジによる
    余分な空セル分割が発生せず、3 列 GFM テーブルとして復元されることを検証する。
    """
    img = np.full((240, 1160), 255, dtype=np.uint8)
    xs = [40, 260, 680, 1100]
    ys = [40, 92, 136, 180, 224]

    # 濃い色帯ヘッダ（輝度 145）と 1 列目の淡色背景（輝度 236）を描画
    img[ys[0] : ys[1], xs[0] : xs[-1]] = 145
    img[ys[1] : ys[-1], xs[0] : xs[1]] = 236

    # 外枠・内部罫線（グレー輝度 165：色帯ヘッダ内では背景と低コントラスト）
    _draw_grid_lines(img, xs, ys, color=165, thickness=2)

    # ヘッダ行に白抜き文字を模した明るい矩形ストローク（センタリング位置）を描画
    for cx in [150, 470, 890]:
        img[52:80, cx - 28 : cx - 18] = 250
        img[52:80, cx - 8 : cx + 2] = 250
        img[52:80, cx + 12 : cx + 24] = 250

    lines: List[StructuredLine] = [
        _make_line(0, "系統", 120, 54, 60, 24),
        _make_line(1, "特徴", 440, 54, 60, 24),
        _make_line(2, "使いどころ", 835, 54, 110, 24),
        _make_line(3, "ペニシリン系", 52, 102, 130, 24),
        _make_line(4, "基本の抗菌薬", 275, 102, 140, 24),
        _make_line(5, "原因菌が感受性を示す感染症で使用する", 695, 102, 340, 24),
        _make_line(6, "セフェム系", 52, 146, 110, 24),
        _make_line(7, "世代で守備範囲が変わる", 275, 146, 220, 24),
        _make_line(8, "感染部位に合わせたいとき", 695, 146, 240, 24),
        _make_line(9, "カルバペネム系", 52, 190, 150, 24),
        _make_line(10, "幅広い細菌を対象とする", 275, 190, 220, 24),
        _make_line(11, "重症感染症やESBL産生菌などを想定するとき", 695, 190, 380, 24),
    ]

    with _make_ctx_from_gray(img) as ctx:
        res = extract_visual_table_in_roi(
            ctx,
            (0.0, 0.0, 1160.0, 240.0),
            lines,
            list(range(len(lines))),
            baseline_thickness=24.0,
        )

    assert res is not None
    assert res.num_rows == 4
    assert res.num_cols == 3
    assert res.output_format == "gfm"
    assert "<table>" not in res.table_text
    assert "系統" in res.table_text
    assert "特徴" in res.table_text
    assert "使いどころ" in res.table_text


def test_compact_redundant_empty_splits_merges_centering_padding_cells():
    """
    _compact_redundant_empty_splits() が、他行では 1 セルの区間内における
    センタリング用空セル分割だけを吸収して列数を最小化し、
    通常の格子表の正当な空セルは保持することを検証する。
    """
    from kkocr.md_table_visual import VisualTableCell, _compact_redundant_empty_splits

    # ヘッダ行のみ 10 列に細切れ（空 | 系統 | 空 | 特徴 | 空 | 空 | 空 | 使いどころ | 空 | 空）
    # 本文 3 行は (0..3), (3..6), (6..10) の 3 列
    cells: List[VisualTableCell] = [
        VisualTableCell(0, 0, 1, 1, (0, 0, 30, 30), "", True),
        VisualTableCell(0, 1, 1, 1, (30, 0, 70, 30), "系統", True),
        VisualTableCell(0, 2, 1, 1, (70, 0, 100, 30), "", True),
        VisualTableCell(0, 3, 1, 1, (100, 0, 150, 30), "特徴", True),
        VisualTableCell(0, 4, 1, 1, (150, 0, 180, 30), "", True),
        VisualTableCell(0, 5, 1, 1, (180, 0, 210, 30), "", True),
        VisualTableCell(0, 6, 1, 1, (210, 0, 240, 30), "", True),
        VisualTableCell(0, 7, 1, 1, (240, 0, 310, 30), "使いどころ", True),
        VisualTableCell(0, 8, 1, 1, (310, 0, 340, 30), "", True),
        VisualTableCell(0, 9, 1, 1, (340, 0, 370, 30), "", True),
    ]
    for r, vals in enumerate(
        [
            ("ペニシリン系", "基本の抗菌薬", "感染症で使用"),
            ("セフェム系", "世代で変化", "感染部位に合わせる"),
            ("カルバペネム系", "幅広い細菌", "重症感染症"),
        ],
        start=1,
    ):
        cells.append(VisualTableCell(r, 0, 1, 3, (0, r * 30, 100, (r + 1) * 30), vals[0]))
        cells.append(VisualTableCell(r, 3, 1, 3, (100, r * 30, 210, (r + 1) * 30), vals[1]))
        cells.append(VisualTableCell(r, 6, 1, 4, (210, r * 30, 370, (r + 1) * 30), vals[2]))

    compacted, new_cols = _compact_redundant_empty_splits(cells, num_rows=4, num_cols=10)
    assert new_cols == 3
    assert len(compacted) == 12
    assert all(c.colspan == 1 and c.rowspan == 1 for c in compacted)
    row0_texts = [c.text for c in compacted if c.row == 0]
    assert row0_texts == ["系統", "特徴", "使いどころ"]

    # 通常の 3 列格子表の正当な空セルは潰れないこと
    normal_cells = [
        VisualTableCell(0, 0, 1, 1, (0, 0, 100, 30), "A", True),
        VisualTableCell(0, 1, 1, 1, (100, 0, 200, 30), "B", True),
        VisualTableCell(0, 2, 1, 1, (200, 0, 300, 30), "C", True),
        VisualTableCell(1, 0, 1, 1, (0, 30, 100, 60), "1"),
        VisualTableCell(1, 1, 1, 1, (100, 30, 200, 60), ""),
        VisualTableCell(1, 2, 1, 1, (200, 30, 300, 60), "3"),
    ]
    kept, kept_cols = _compact_redundant_empty_splits(normal_cells, num_rows=2, num_cols=3)
    assert kept_cols == 3
    assert [c.text for c in kept if c.row == 1] == ["1", "", "3"]


def test_closed_table_excludes_outer_unit_and_note_and_rejects_empty_span_table() -> None:
    """
    外枠の閉じた有線表では、上下の外側にある単位・注釈テキストを
    仮想行として飲み込まないこと、および全幅2行だけの空の表を棄却することを検証する。
    """
    img = np.full((360, 620), 255, dtype=np.uint8)
    xs = [60, 240, 420, 560]
    ys = [70, 140, 210, 280]
    _draw_grid_lines(img, xs, ys, color=0, thickness=2)

    outer_lines = [
        _make_line(0, "(単位:千円)", 470, 40, 80, 18),
        _make_line(1, "※出典テスト", 330, 300, 220, 18),
    ]
    with _make_ctx_from_gray(img) as ctx:
        # 1) 外側の単位・注釈の2行しか残っていない場合は空の表を返さない
        res_outer_only = extract_visual_table_in_roi(
            ctx, (50, 35, 570, 325), outer_lines, [0, 1], baseline_thickness=18.0
        )
        assert res_outer_only is None

        # 2) 表本体の行も含めた場合は、上下の外側行を表の行数に飲み込まない
        all_lines = outer_lines + [
            _make_line(2, "区分", 100, 95, 60, 20),
            _make_line(3, "内容", 290, 95, 60, 20),
            _make_line(4, "金額", 460, 95, 60, 20),
            _make_line(5, "A", 100, 165, 40, 20),
            _make_line(6, "項目1", 290, 165, 70, 20),
            _make_line(7, "100", 460, 165, 50, 20),
            _make_line(8, "B", 100, 235, 40, 20),
            _make_line(9, "項目2", 290, 235, 70, 20),
            _make_line(10, "200", 460, 235, 50, 20),
        ]
        res_full = extract_visual_table_in_roi(
            ctx, (50, 35, 570, 325), all_lines, list(range(len(all_lines))), baseline_thickness=18.0
        )
        assert res_full is not None
        assert res_full.num_rows == 3
        assert "(単位:千円)" not in res_full.table_text
        assert "※出典テスト" not in res_full.table_text


def test_apply_visual_table_blocks_skips_already_table_markdown_block() -> None:
    """既に TableCenterNet 等で table_markdown 化済みの表ブロックを再解析しないことを検証する。"""
    img = np.full((360, 620), 255, dtype=np.uint8)
    xs = [60, 240, 420, 560]
    ys = [70, 140, 210, 280]
    _draw_grid_lines(img, xs, ys, color=0, thickness=2)

    existing_table = _make_line(10, "", 60, 70, 500, 210)
    existing_table.table_markdown = "<table><tbody><tr><td>既存表</td></tr></tbody></table>"
    lines = [
        _make_line(0, "(単位:千円)", 470, 55, 80, 12),
        existing_table,
        _make_line(20, "※出典テスト", 330, 285, 220, 12),
    ]
    tb = XmlLayoutBlock(block_type="表組", kind="table", x=60, y=70, width=500, height=210)

    with _make_ctx_from_gray(img) as ctx:
        out = detect_and_format_tables_with_guards(
            lines,
            page_w=620,
            page_h=360,
            baseline_thickness=18.0,
            table_blocks=[tb],
            page_img_ctx=ctx,
        )

    table_lines = [l for l in out if l.table_markdown]
    assert len(table_lines) == 1
    assert table_lines[0].table_markdown == "<table><tbody><tr><td>既存表</td></tr></tbody></table>"
    plain_texts = [l.text for l in out if not l.table_markdown]
    assert "(単位:千円)" in plain_texts
    assert "※出典テスト" in plain_texts


def test_cell_figure_extracted_and_embedded_as_img(tmp_path) -> None:
    """
    データセル内に色付きイラスト（図版）がある場合、assets ディレクトリへ PNG 切り出しされ、
    HTML <table> と EPUB XHTML 変換後も <img src="..." alt="..."/> として保持されることを検証する。
    """
    rgb = np.full((340, 620, 3), 255, dtype=np.uint8)
    xs = [40, 240, 580]
    ys = [40, 100, 220, 320]
    # 罫線描画
    for x in xs:
        cv2.line(rgb, (x, ys[0]), (x, ys[-1]), (40, 40, 40), 2)
    for y in ys:
        cv2.line(rgb, (xs[0], y), (xs[-1], y), (40, 40, 40), 2)
    # ヘッダ色帯
    rgb[ys[0] + 2 : ys[1] - 1, xs[0] + 2 : xs[-1] - 1] = (170, 160, 40)
    # 1行目左セルに紫色の球状イラストを描画
    cv2.circle(rgb, (110, 165), 22, (190, 110, 140), -1)
    cv2.circle(rgb, (150, 165), 22, (190, 110, 140), -1)
    # 2行目左セルにピンク色の棒状イラストを描画
    cv2.rectangle(rgb, (105, 248), (125, 305), (140, 80, 230), -1)

    pil_img = Image.fromarray(cv2.cvtColor(rgb, cv2.COLOR_BGR2RGB), mode="RGB")
    lines = [
        _make_line(0, "区分け", 100, 60, 70, 20),
        _make_line(1, "特徴", 380, 60, 50, 20),
        _make_line(2, "GPC cluster", 55, 110, 110, 18),
        _make_line(3, "ブドウの房のように集まる球菌", 260, 145, 260, 20),
        _make_line(4, "GNR", 55, 228, 45, 18),
        _make_line(5, "細長い棒状の菌", 260, 260, 150, 20),
    ]
    assets_dir = tmp_path / "assets"

    with PageImageContext(pil_image=pil_img) as ctx:
        res = extract_visual_table_in_roi(
            ctx,
            (20, 20, 600, 335),
            lines,
            list(range(len(lines))),
            baseline_thickness=18.0,
            assets_dir=str(assets_dir),
            page_idx=1,
            table_idx=0,
        )

    assert res is not None
    assert res.output_format == "html"
    assert '<img src="assets/table_p0001_t00_r01_c00.png"' in res.table_text
    assert '<img src="assets/table_p0001_t00_r02_c00.png"' in res.table_text
    assert (assets_dir / "table_p0001_t00_r01_c00.png").is_file()
    assert (assets_dir / "table_p0001_t00_r02_c00.png").is_file()
    # 図を含まない右列セルには img が付かないこと
    assert "table_p0001_t00_r01_c01.png" not in res.table_text
    assert "table_p0001_t00_r02_c01.png" not in res.table_text

    # EPUB XHTML 変換後も <img> が整形式で維持されること
    parsed = parse_html_table(res.table_text)
    assert parsed is not None
    assert len(parsed.rows[1].cells[0].images) == 1
    assert parsed.rows[1].cells[0].images[0][0] == "assets/table_p0001_t00_r01_c00.png"
    xhtml = render_table_to_xhtml(parsed)
    ET.fromstring(xhtml)
    assert '<img src="assets/table_p0001_t00_r01_c00.png"' in xhtml
