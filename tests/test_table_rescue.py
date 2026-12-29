"""三線表・交互縞表 2段階レスキュー (md_table_rescue.py) のオフライン単体テスト。"""
from __future__ import annotations

from typing import List, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw

from benchmarks.dataset_generator import load_font
from kkocr.md_layout_types import StructuredLine
from kkocr.md_layout_utils import PageImageContext
from kkocr.md_table_rescue import (
    detect_unmarked_semi_or_zebra_table_rois,
    rescue_merged_line_tables,
)
from kkocr.md_table_utils import detect_and_format_tables_with_guards


def _make_merged_line(order: int, text: str, x: int, y: int, w: int, h: int = 24) -> StructuredLine:
    return StructuredLine(
        page_idx=1,
        order=order,
        text=text,
        line_type="本文",
        x=x,
        y=y,
        width=w,
        height=h,
        is_vertical=False,
        first_ink_pos=x,
        conf=0.95,
    )


def _render_table_img(
    rows: List[List[str]],
    *,
    three_line: bool = False,
    zebra: bool = False,
) -> Tuple[np.ndarray, List[StructuredLine]]:
    w, h = 1240, 700
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f = load_font(22, bold=False)
    xs = [80, 440, 800, 1160]
    ys = [120, 190, 260, 330, 400]

    if zebra:
        d.rectangle([xs[0], ys[0], xs[-1], ys[1]], fill=(205, 218, 235))
        d.rectangle([xs[0], ys[2], xs[-1], ys[3]], fill=(235, 240, 246))
    if three_line:
        for rl in (0, 1, 4):
            d.line([(xs[0], ys[rl]), (xs[-1], ys[rl])], fill=(25, 25, 25), width=3)

    merged_lines: List[StructuredLine] = []
    for r, row in enumerate(rows):
        for c, txt in enumerate(row):
            d.text((xs[c] + 30, ys[r] + 22), txt, font=f, fill=(20, 20, 20))
        merged_lines.append(_make_merged_line(r, "".join(row), xs[0] + 20, ys[r] + 20, xs[-1] - xs[0] - 80, 24))

    return np.array(im, dtype=np.uint8), merged_lines


def test_rescue_three_line_table_with_mock_recognizer() -> None:
    rows = [
        ["アルゴリズム", "再現率", "速度ms"],
        ["基準手法", "0.72", "14"],
        ["座標手法", "0.84", "19"],
        ["提案手法", "0.93", "23"],
    ]
    rgb, lines = _render_table_img(rows, three_line=True)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    rois = detect_unmarked_semi_or_zebra_table_rois(gray, lines, baseline_thickness=22.0)
    assert len(rois) == 1
    assert rois[0].kind == "three_line"
    assert len(rois[0].col_intervals) == 3

    expected_flat = [cell for row in rows for cell in row]

    def mock_rec(page_bgr: np.ndarray, bboxes: Sequence[Tuple[int, int, int, int]]) -> List[str]:
        assert len(bboxes) == len(expected_flat)
        return list(expected_flat)

    with PageImageContext(pil_image=Image.fromarray(rgb)) as ctx:
        rescued_lines, added_blocks = rescue_merged_line_tables(
            lines, ctx, baseline_thickness=22.0, recognizer_fn=mock_rec
        )
        assert len(added_blocks) == 1
        assert len(rescued_lines) == 12
        formatted = detect_and_format_tables_with_guards(
            rescued_lines, 1240, 700, 22.0, table_blocks=added_blocks, page_img_ctx=ctx
        )

    tbl_mds = [ln.table_markdown for ln in formatted if ln.table_markdown]
    assert len(tbl_mds) == 1
    assert "提案手法" in tbl_mds[0]
    assert "0.93" in tbl_mds[0]


def test_rescue_zebra_table_with_mock_recognizer() -> None:
    rows = [
        ["プラン", "価格", "保存量"],
        ["基本", "500円", "10GB"],
        ["標準", "1200円", "50GB"],
        ["上位", "2400円", "200GB"],
    ]
    rgb, lines = _render_table_img(rows, zebra=True)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)

    rois = detect_unmarked_semi_or_zebra_table_rois(gray, lines, baseline_thickness=22.0)
    assert len(rois) == 1
    assert rois[0].kind == "color_band"
    assert len(rois[0].col_intervals) == 3

    expected_flat = [cell for row in rows for cell in row]
    with PageImageContext(pil_image=Image.fromarray(rgb)) as ctx:
        rescued_lines, added_blocks = rescue_merged_line_tables(
            lines,
            ctx,
            baseline_thickness=22.0,
            recognizer_fn=lambda _img, bbs: list(expected_flat),
        )
    assert len(added_blocks) == 1
    assert len(rescued_lines) == 12


def test_rescue_does_not_trigger_on_normal_prose() -> None:
    w, h = 1240, 700
    im = Image.new("RGB", (w, h), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f = load_font(22, bold=False)
    prose = [
        "これは通常の日本語散文段落であり、水平罫線も色帯も含まれていません。",
        "二行目の文章も連続して配置されているため表候補としては扱われません。",
        "三行目の文章でも全行を縦貫通する空白列ガターは存在しない想定です。",
        "四行目で段落のまとめを述べており誤検出が発生しないことを確認します。",
    ]
    lines: List[StructuredLine] = []
    for i, txt in enumerate(prose):
        d.text((80, 120 + i * 44), txt, font=f, fill=(20, 20, 20))
        lines.append(_make_merged_line(i, txt, 80, 120 + i * 44, 960, 24))

    gray = cv2.cvtColor(np.array(im, dtype=np.uint8), cv2.COLOR_RGB2GRAY)
    assert detect_unmarked_semi_or_zebra_table_rois(gray, lines, baseline_thickness=22.0) == []


def test_rescue_safe_fallback_when_recognizer_returns_none() -> None:
    rows = [
        ["手法", "精度", "時間"],
        ["A", "0.8", "10"],
        ["B", "0.9", "12"],
        ["C", "0.95", "15"],
    ]
    rgb, lines = _render_table_img(rows, three_line=True)
    with PageImageContext(pil_image=Image.fromarray(rgb)) as ctx:
        out_lines, added_blocks = rescue_merged_line_tables(
            lines, ctx, baseline_thickness=22.0, recognizer_fn=lambda _img, _bbs: None
        )
    assert added_blocks == []
    assert out_lines == lines
