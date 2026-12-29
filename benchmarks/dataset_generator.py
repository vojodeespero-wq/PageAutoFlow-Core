"""
PageAutoFlow 比較ベンチマーク用 決定論的データセット生成器

著作権クリアかつ再現可能なテストコーパス（シード固定）を 3 トラックで生成する:
- Track A1: 多段組・読み順スイート（12 カテゴリ × 複数バリエーション）
- Track A2: 表復元スイート（10 カテゴリ、非表誤検出ガード含む）
- Track B : 実画像 End-to-End スイート（クリーン版 + スキャン劣化版）
"""
from __future__ import annotations

import json
import math
import os
import random
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from kkocr.md_layout_types import StructuredLine, XmlLayoutBlock


# ---------------------------------------------------------------------------
# 日本語フォント解決
# ---------------------------------------------------------------------------

_FONT_CANDIDATES_REGULAR = [
    r"C:\Windows\Fonts\BIZ-UDGothicR.ttc",
    r"C:\Windows\Fonts\YuGothR.ttc",
    r"C:\Windows\Fonts\meiryo.ttc",
    r"C:\Windows\Fonts\msgothic.ttc",
    # Linux / Ubuntu 日本語フォント候補
    "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
    "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
]

_FONT_CANDIDATES_BOLD = [
    r"C:\Windows\Fonts\BIZ-UDGothicB.ttc",
    r"C:\Windows\Fonts\YuGothB.ttc",
    r"C:\Windows\Fonts\meiryob.ttc",
    r"C:\Windows\Fonts\BIZ-UDGothicR.ttc",
    r"C:\Windows\Fonts\msgothic.ttc",
    # Linux / Ubuntu 日本語フォント候補
    "/usr/share/fonts/opentype/ipafont-gothic/ipag.ttf",
    "/usr/share/fonts/truetype/fonts-japanese-gothic.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
]


def find_japanese_font_path(bold: bool = False) -> str:
    """利用可能な Windows 日本語フォントのパスを返す。"""
    candidates = _FONT_CANDIDATES_BOLD if bold else _FONT_CANDIDATES_REGULAR
    for path in candidates:
        if os.path.exists(path):
            return path
    raise FileNotFoundError("日本語システムフォントが見つかりません。")


def load_font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont:
    """指定サイズの PIL フォントを読み込む。"""
    return ImageFont.truetype(find_japanese_font_path(bold=bold), size=size)


# ---------------------------------------------------------------------------
# データクラス定義
# ---------------------------------------------------------------------------

@dataclass
class ReadingOrderCase:
    """Track A1: 段組み・読み順ベンチマーク 1 ケース。"""

    case_id: str
    category: str
    description: str
    page_w: int
    page_h: int
    is_vertical: bool
    lines: List[StructuredLine]
    id_by_order: Dict[int, str]
    gold_ids: List[str]
    gold_col_map: Dict[str, int]
    table_blocks: List[XmlLayoutBlock] = field(default_factory=list)


@dataclass
class TableBenchCase:
    """Track A2: 表復元ベンチマーク 1 ケース。"""

    case_id: str
    category: str
    description: str
    is_negative: bool
    page_w: int
    page_h: int
    baseline_thickness: float
    gray_image: np.ndarray
    lines: List[StructuredLine]
    table_blocks: List[XmlLayoutBlock]
    gold_html: str  # 非表の場合は ""
    expected_format: str  # "gfm" | "html" | "none"


# ---------------------------------------------------------------------------
# Track A1 ヘルパー・生成関数
# ---------------------------------------------------------------------------

def _mk_hline(
    order: int,
    text: str,
    x: int,
    y: int,
    w: int,
    h: int = 20,
    line_type: str = "本文",
    heading_level: int = 0,
    textblock_id: int = -1,
) -> StructuredLine:
    return StructuredLine(
        page_idx=1,
        order=order,
        text=text,
        line_type=line_type,
        x=int(x),
        y=int(y),
        width=max(4, int(w)),
        height=max(4, int(h)),
        is_vertical=False,
        first_ink_pos=int(x),
        heading_level=heading_level,
        textblock_id=textblock_id,
        conf=0.96,
    )


def _mk_vline(
    order: int,
    text: str,
    x: int,
    y: int,
    w: int = 24,
    h: int = 320,
    line_type: str = "本文",
    textblock_id: int = -1,
) -> StructuredLine:
    return StructuredLine(
        page_idx=1,
        order=order,
        text=text,
        line_type=line_type,
        x=int(x),
        y=int(y),
        width=max(4, int(w)),
        height=max(4, int(h)),
        is_vertical=True,
        first_ink_pos=int(y),
        textblock_id=textblock_id,
        conf=0.96,
    )


def _shuffle_lines_deterministic(
    items: List[Tuple[str, int, StructuredLine]],
    rng: random.Random,
    *,
    mode: str = "row_interleave",
) -> Tuple[List[StructuredLine], Dict[int, str], List[str], Dict[str, int]]:
    """正解順アイテム列から、評価用に乱れた入力順序を生成する。"""
    gold_ids = [item_id for item_id, _, _ in items]
    gold_col_map = {item_id: col for item_id, col, _ in items}

    if mode == "row_interleave":
        # 物理 Y 座標（横書き）または X 降順（縦書き）で横串に並べて段組を破壊する
        is_vert = items[0][2].is_vertical if items else False
        if is_vert:
            shuffled = sorted(items, key=lambda it: (-(it[2].x + it[2].width * 0.5), it[2].y))
        else:
            shuffled = sorted(items, key=lambda it: (it[2].y + it[2].height * 0.5, it[2].x))
    else:
        shuffled = list(items)
        rng.shuffle(shuffled)

    lines: List[StructuredLine] = []
    id_by_order: Dict[int, str] = {}
    for idx, (item_id, _, line) in enumerate(shuffled, start=1):
        copied = StructuredLine(
            page_idx=line.page_idx,
            order=idx,
            text=line.text,
            line_type=line.line_type,
            x=line.x,
            y=line.y,
            width=line.width,
            height=line.height,
            is_vertical=line.is_vertical,
            first_ink_pos=line.first_ink_pos,
            mean_ink=line.mean_ink,
            heading_level=line.heading_level,
            is_bold_line=line.is_bold_line,
            speaker_prefix=line.speaker_prefix,
            textblock_id=line.textblock_id,
            conf=line.conf,
            is_caption_or_note=line.is_caption_or_note,
        )
        lines.append(copied)
        id_by_order[idx] = item_id
    return lines, id_by_order, gold_ids, gold_col_map


def _sample_prose(col_label: str, line_no: int) -> str:
    templates = [
        f"{col_label}の{line_no}行目では文書解析における背景と目的を整理している。",
        f"{col_label}の{line_no}行目では射影ヒストグラムの閾値設定を解説する。",
        f"{col_label}の{line_no}行目では従来手法と比較した時の差異を確認する。",
        f"{col_label}の{line_no}行目では表領域と本文領域の分離手順を記述した。",
        f"{col_label}の{line_no}行目では実データへの適用に向けた注意点をまとめる。",
        f"{col_label}の{line_no}行目では後段のMarkdown出力への影響を検証する。",
    ]
    return templates[(line_no - 1) % len(templates)]


def _build_ro_basic_columns(add_fn: Any) -> None:
    """横書き2段組・3段組（狭ガター）ケースを追加する。"""
    for v in range(5):
        n_rows = 6 + v * 2
        gutter = 60 - v * 6
        col_w = 480
        items = [
            (f"c{c}_r{r}", c, _mk_hline(0, _sample_prose(f"第{c+1}段", r + 1), 80 + c * (col_w + gutter), 120 + r * 36, col_w))
            for c in range(2)
            for r in range(n_rows)
        ]
        add_fn(f"ro_2col_{v+1:02d}", "horiz_2col", f"横書き2段組(行={n_rows}, ガター={gutter}px)", 1200, 1600, False, items)

    for v in range(5):
        n_rows = 5 + v
        gutter = [40, 28, 16, 4, -2][v]
        col_w = 340
        items = [
            (f"c{c}_r{r}", c, _mk_hline(0, _sample_prose(f"第{c+1}段", r + 1), 60 + c * (col_w + gutter), 120 + r * 34, col_w))
            for c in range(3)
            for r in range(n_rows)
        ]
        add_fn(f"ro_3col_{v+1:02d}", "horiz_3col_tight", f"横書き3段組(ガター={gutter}px)", 1200, 1600, False, items)


def _build_ro_complex_layouts(add_fn: Any) -> None:
    """段抜き見出し・サイドバー・入れ子段組・見開きケースを追加する。"""
    for v in range(5):
        n_rows = 4 + v
        items = [
            ("title", 0, _mk_hline(0, f"特集タイトル {v+1}：多段組解析の検証", 60, 40, 1080, 34, "タイトル本文", 1)),
            ("span_h", 1, _mk_hline(0, "左2段を跨ぐ中見出しテキスト", 60, 110, 700, 26, "タイトル本文", 2)),
        ]
        for r in range(n_rows):
            items.append((f"c0_r{r}", 1, _mk_hline(0, _sample_prose("左段", r + 1), 60, 160 + r * 34, 330)))
            items.append((f"c1_r{r}", 2, _mk_hline(0, _sample_prose("中段", r + 1), 430, 160 + r * 34, 330)))
        for r in range(n_rows + 1):
            items.append((f"c2_r{r}", 3, _mk_hline(0, _sample_prose("右段", r + 1), 800, 114 + r * 34, 340)))
        add_fn(f"ro_span_{v+1:02d}", "spanning_heading_3col", f"左2段抜き見出し+3段組(v{v+1})", 1200, 1600, False, items)

    for v in range(5):
        items = [
            (f"main_{r}", 0, _mk_hline(0, _sample_prose("本文領域", r + 1), 60, 120 + r * 36, 720))
            for r in range(8 + v)
        ] + [
            (f"side_{r}", 1, _mk_hline(0, f"補足メモ{r+1}：用語解説と参照先", 840, 120 + r * 38, 290))
            for r in range(5 + v)
        ]
        add_fn(f"ro_side_{v+1:02d}", "asymmetric_sidebar", f"非対称サイドバー(v{v+1})", 1200, 1600, False, items)

    for v in range(5):
        n_top = 4 + (v % 3)
        n_bot = 4 + (v % 2)
        items = [
            (f"top_{c}_{r}", c, _mk_hline(0, _sample_prose(f"上段{c+1}", r + 1), 60 + c * 560, 100 + r * 34, 510))
            for c in range(2)
            for r in range(n_top)
        ]
        banner_y = 100 + n_top * 34 + 55
        items.append(("banner", 2, _mk_hline(0, "中央全幅セクション見出しバナー", 60, banner_y, 1070, 28, "タイトル本文", 2)))
        bot_y = banner_y + 65
        items.extend(
            (f"bot_{c}_{r}", 3 + c, _mk_hline(0, _sample_prose(f"下段{c+1}", r + 1), 60 + c * 370, bot_y + r * 34, 330))
            for c in range(3)
            for r in range(n_bot)
        )
        add_fn(f"ro_nest_{v+1:02d}", "nested_2to3_banner", f"上2段+バナー+下3段(v{v+1})", 1200, 1600, False, items)

    for v in range(5):
        n_rows = 5 + (v % 3)
        items = [
            (f"lp_c{c}_r{r}", c, _mk_hline(0, _sample_prose(f"左P段{c+1}", r + 1), 60 + c * 530, 140 + r * 34, 480))
            for c in range(2)
            for r in range(n_rows)
        ] + [
            (f"rp_c{c}_r{r}", 2 + c, _mk_hline(0, _sample_prose(f"右P段{c+1}", r + 1), 1300 + c * 530, 140 + r * 34, 480))
            for c in range(2)
            for r in range(n_rows)
        ]
        add_fn(f"ro_spread_{v+1:02d}", "spread_dual_2col", f"見開き左右各2段組(v{v+1})", 2400, 1600, False, items)


def _build_ro_vertical_and_mixed(add_fn: Any, rng: random.Random) -> None:
    """縦書き・表原子化・キャプション・ノイズ・囲み記事・箇条書きケースを追加する。"""
    for v in range(5):
        if v < 2:
            n_cols = 8 + v * 2
            items = [
                (f"vc_{idx}", 0, _mk_vline(0, f"縦書き第{idx+1}行の本文テキストを右から左へ読む。", 1040 - idx * 54, 100, 26, 900))
                for idx in range(n_cols)
            ]
            add_fn(f"ro_vert_{v+1:02d}", "vertical_2tier", f"縦書き単段(行={n_cols})", 1200, 1600, True, items)
        else:
            n_cols = 5 + (v - 2)
            items = [
                (f"vt{tier}_c{idx}", tier, _mk_vline(0, f"縦{tier+1}段第{idx+1}行の文章です。", 1040 - idx * 62, y0, 26, 560))
                for tier, y0 in [(0, 100), (1, 780)]
                for idx in range(n_cols)
            ]
            add_fn(f"ro_vert_{v+1:02d}", "vertical_2tier", f"縦書き上下2段組(列={n_cols})", 1200, 1600, True, items)

    for v in range(5):
        tb = XmlLayoutBlock(block_type="表組", kind="table", x=60, y=290, width=500, height=180)
        items = (
            [(f"c0_top_{r}", 0, _mk_hline(0, _sample_prose("左段上", r + 1), 60, 120 + r * 34, 490)) for r in range(3)]
            + [(f"tbl_{tr}_{tc}", 0, _mk_hline(0, f"値{tr}{tc}", 80 + tc * 155, 310 + tr * 48, 120, 22)) for tr in range(3) for tc in range(3)]
            + [(f"c0_bot_{r}", 0, _mk_hline(0, _sample_prose("左段下", r + 1), 60, 520 + r * 34, 490)) for r in range(3)]
            + [(f"c1_{r}", 1, _mk_hline(0, _sample_prose("右段", r + 1), 630, 120 + r * 36, 490)) for r in range(10)]
        )
        add_fn(f"ro_tbl_{v+1:02d}", "two_col_with_table", f"2段組+左段内インライン表(v{v+1})", 1200, 1600, False, items, table_blocks=[tb])

    for v in range(5):
        items = (
            [("head", 0, _mk_hline(0, "図表付きレポートの概要", 60, 48, 1080, 32, "タイトル本文", 1))]
            + [(f"c0_{r}", 1, _mk_hline(0, _sample_prose("左段", r + 1), 60, 130 + r * 36, 490)) for r in range(4)]
            + [(f"c1_{r}", 2, _mk_hline(0, _sample_prose("右段", r + 1), 630, 130 + r * 36, 490)) for r in range(4)]
            + [("cap", 3, _mk_hline(0, "図1 構成図と各モジュール間のデータフロー", 180, 560, 840, 18, "キャプション", 0))]
            + [(f"bc0_{r}", 4, _mk_hline(0, _sample_prose("下部左", r + 1), 60, 640 + r * 36, 490)) for r in range(4)]
            + [(f"bc1_{r}", 5, _mk_hline(0, _sample_prose("下部右", r + 1), 630, 640 + r * 36, 490)) for r in range(4)]
        )
        add_fn(f"ro_fig_{v+1:02d}", "two_col_with_caption", f"2段組+中央キャプション(v{v+1})", 1200, 1600, False, items)

    for v in range(5):
        n_cols = 2 if v % 2 == 0 else 3
        col_w = 480 if n_cols == 2 else 320
        gutter = 60 if n_cols == 2 else 46
        items = [
            (
                f"c{c}_r{r}",
                c,
                _mk_hline(
                    0,
                    _sample_prose(f"段{c+1}", r + 1),
                    70 + c * (col_w + gutter) + rng.randint(-6, 6),
                    120 + r * 38 + rng.randint(-4, 4),
                    col_w + rng.randint(-12, 8),
                ),
            )
            for c in range(n_cols)
            for r in range(6)
        ]
        add_fn(f"ro_jit_{v+1:02d}", "coord_jitter_noise", f"{n_cols}段組+座標ジッター(v{v+1})", 1200, 1600, False, items)

    for v in range(5):
        items = (
            [(f"t{c}_{r}", c, _mk_hline(0, _sample_prose(f"上{c+1}", r + 1), 60 + c * 550, 110 + r * 34, 490)) for c in range(2) for r in range(4)]
            + [(f"box_{r}", 2, _mk_hline(0, f"囲み解説{r+1}：この領域は2段を横断する要約コラムである。", 100, 320 + r * 36, 980, 20)) for r in range(3)]
            + [(f"b{c}_{r}", 3 + c, _mk_hline(0, _sample_prose(f"下{c+1}", r + 1), 60 + c * 550, 500 + r * 34, 490)) for c in range(2) for r in range(4)]
        )
        add_fn(f"ro_box_{v+1:02d}", "two_col_full_callout", f"2段組+途中全幅囲み(v{v+1})", 1200, 1600, False, items)

    for v in range(5):
        items = [
            (f"c{c}_r{r}", c, _mk_hline(0, f"・項目{c+1}-{r+1}：確認事項の簡潔な説明", 70 + c * 540, 120 + r * 36, 440, 20))
            for c in range(2)
            for r in range(6 + v)
        ]
        add_fn(f"ro_bul_{v+1:02d}", "two_col_short_bullets", f"2段組短文箇条書き(v{v+1})", 1200, 1600, False, items)


def generate_reading_order_dataset(seed: int = 42) -> List[ReadingOrderCase]:
    """Track A1 の 12 カテゴリ × 各 5 バリエーション = 60 ケースを生成する。"""
    rng = random.Random(seed)
    cases: List[ReadingOrderCase] = []

    def _add(
        case_id: str,
        category: str,
        desc: str,
        page_w: int,
        page_h: int,
        is_vertical: bool,
        items: List[Tuple[str, int, StructuredLine]],
        table_blocks: Optional[List[XmlLayoutBlock]] = None,
        shuffle_mode: str = "row_interleave",
    ) -> None:
        lines, id_map, gold_ids, col_map = _shuffle_lines_deterministic(items, rng, mode=shuffle_mode)
        cases.append(
            ReadingOrderCase(
                case_id=case_id,
                category=category,
                description=desc,
                page_w=page_w,
                page_h=page_h,
                is_vertical=is_vertical,
                lines=lines,
                id_by_order=id_map,
                gold_ids=gold_ids,
                gold_col_map=col_map,
                table_blocks=list(table_blocks or []),
            )
        )

    _build_ro_basic_columns(_add)
    _build_ro_complex_layouts(_add)
    _build_ro_vertical_and_mixed(_add, rng)
    return cases


# ---------------------------------------------------------------------------
# Track A2 ヘルパー・生成関数（表復元 + 非表 Negative）
# ---------------------------------------------------------------------------

def _draw_grid_table_image(
    width: int,
    height: int,
    xs: Sequence[int],
    ys: Sequence[int],
    *,
    skip_v: Sequence[Tuple[int, int]] = (),
    skip_h: Sequence[Tuple[int, int]] = (),
    bg_color: int = 255,
    line_color: int = 0,
    thickness: int = 2,
    dashed: bool = False,
    zebra_color: Optional[int] = None,
    header_fill: Optional[int] = None,
) -> np.ndarray:
    """指定した格子座標・結合セル・背景色で表画像を生成する。"""
    img = np.full((height, width), bg_color, dtype=np.uint8)
    n_rows = len(ys) - 1
    n_cols = len(xs) - 1

    if header_fill is not None and n_rows >= 1:
        img[ys[0]:ys[1], xs[0]:xs[-1]] = header_fill
    if zebra_color is not None:
        for r in range(1, n_rows):
            if r % 2 == 0:
                img[ys[r]:ys[r + 1], xs[0]:xs[-1]] = zebra_color

    skip_v_set = set(skip_v)
    skip_h_set = set(skip_h)

    def _draw_line(p1: Tuple[int, int], p2: Tuple[int, int]) -> None:
        if not dashed:
            cv2.line(img, p1, p2, line_color, thickness)
            return
        # かすれ罫線（短い欠損を周期的に入れる）
        dist = int(math.hypot(p2[0] - p1[0], p2[1] - p1[1]))
        if dist == 0:
            return
        steps = max(1, dist // 18)
        for s in range(steps):
            if s % 5 == 2:
                continue
            t0 = float(s) / float(steps)
            t1 = min(1.0, float(s + 0.85) / float(steps))
            q1 = (int(p1[0] + (p2[0] - p1[0]) * t0), int(p1[1] + (p2[1] - p1[1]) * t0))
            q2 = (int(p1[0] + (p2[0] - p1[0]) * t1), int(p1[1] + (p2[1] - p1[1]) * t1))
            cv2.line(img, q1, q2, line_color, thickness)

    for r in range(n_rows):
        for cl in range(len(xs)):
            if (r, cl) in skip_v_set:
                continue
            _draw_line((xs[cl], ys[r]), (xs[cl], ys[r + 1]))

    for rl in range(len(ys)):
        for c in range(n_cols):
            if (rl, c) in skip_h_set:
                continue
            _draw_line((xs[c], ys[rl]), (xs[c + 1], ys[rl]))

    return img


def _render_cell_texts_on_gray(
    gray: np.ndarray,
    lines: Sequence[StructuredLine],
    *,
    text_color: int = 20,
    font_size: int = 18,
) -> np.ndarray:
    """表画像の指定座標に文字テキストを描画する（OCR 行ボックスと視覚画像を整合させる）。"""
    pil = Image.fromarray(gray, mode="L")
    draw = ImageDraw.Draw(pil)
    font = load_font(font_size, bold=False)
    for ln in lines:
        draw.text((ln.x, ln.y), ln.text, fill=text_color, font=font)
    return np.array(pil, dtype=np.uint8)


def _html_table_from_rows(headers: List[List[Tuple[str, int, int]]], body: List[List[Tuple[str, int, int]]]) -> str:
    """(text, rowspan, colspan) タプル配列から整形式 HTML <table> を生成する。"""
    def _cell(tag: str, text: str, rs: int, cs: int) -> str:
        attrs = ""
        if rs > 1:
            attrs += f' rowspan="{rs}"'
        if cs > 1:
            attrs += f' colspan="{cs}"'
        return f"<{tag}{attrs}>{text}</{tag}>"

    parts = ["<table>"]
    if headers:
        parts.append("<thead>")
        for row in headers:
            parts.append("<tr>" + "".join(_cell("th", t, rs, cs) for t, rs, cs in row) + "</tr>")
        parts.append("</thead>")
    if body:
        parts.append("<tbody>")
        for row in body:
            parts.append("<tr>" + "".join(_cell("td", t, rs, cs) for t, rs, cs in row) + "</tr>")
        parts.append("</tbody>")
    parts.append("</table>")
    return "".join(parts)


def _add_tbl_simple_and_spanned(cases: List[TableBenchCase]) -> None:
    """単純格子表・colspan 多段ヘッダ・rowspan+colspan 複合表を追加する。"""
    for v in range(5):
        n_rows = 3 + v
        n_cols = 3 + (v % 3)
        xs = [60 + c * 150 for c in range(n_cols + 1)]
        ys = [60 + r * 58 for r in range(n_rows + 1)]
        w, h = xs[-1] + 60, ys[-1] + 60
        lines: List[StructuredLine] = []
        hdr_row = []
        order = 0
        for c in range(n_cols):
            txt = ["項目", "数量", "単価", "金額", "備考"][c]
            hdr_row.append((txt, 1, 1))
            lines.append(_mk_hline(order, txt, xs[c] + 18, ys[0] + 18, 60, 20))
            order += 1
        body = []
        for r in range(1, n_rows):
            b_row = []
            for c in range(n_cols):
                txt = f"品目{r}" if c == 0 else str((r * 10 + c) * 5)
                b_row.append((txt, 1, 1))
                lines.append(_mk_hline(order, txt, xs[c] + 18, ys[r] + 18, 70, 20))
                order += 1
            body.append(b_row)
        img = _render_cell_texts_on_gray(_draw_grid_table_image(w, h, xs, ys), lines)
        tb = XmlLayoutBlock("表組", "table", xs[0] - 8, ys[0] - 8, xs[-1] - xs[0] + 16, ys[-1] - ys[0] + 16)
        cases.append(TableBenchCase(
            f"tbl_grid_{v+1:02d}", "simple_grid", f"単純格子表 {n_rows}x{n_cols}", False,
            w, h, 20.0, img, lines, [tb], _html_table_from_rows([hdr_row], body), "gfm",
        ))

    for v in range(5):
        ys = [50, 110, 170, 230, 290, 350]
        skip_h = [(1, 0)]
        if v % 2 == 0:
            xs = [50, 210, 370, 530, 690, 850]
            w, h = 900, 400
            skip_v = [(0, 2), (0, 4)]
            hdr = [
                [("区分", 2, 1), ("2025年度", 1, 2), ("2026年度", 1, 2)],
                [("売上", 1, 1), ("利益", 1, 1), ("売上", 1, 1), ("利益", 1, 1)],
            ]
            lines = [
                _mk_hline(0, "区分", 90, 100, 60, 20),
                _mk_hline(1, "2025年度", 310, 70, 110, 20),
                _mk_hline(2, "2026年度", 630, 70, 110, 20),
                _mk_hline(3, "売上", 255, 130, 60, 20),
                _mk_hline(4, "利益", 415, 130, 60, 20),
                _mk_hline(5, "売上", 575, 130, 60, 20),
                _mk_hline(6, "利益", 735, 130, 60, 20),
            ]
            body = []
            order = 7
            for ri, reg in enumerate(["東日本", "西日本", "海外"]):
                vals = [str(500 + ri * 40 + v * 10), str(120 + ri * 15), str(540 + ri * 45), str(140 + ri * 20)]
                body.append([(reg, 1, 1)] + [(val, 1, 1) for val in vals])
                lines.append(_mk_hline(order, reg, 80, ys[2 + ri] + 20, 80, 20))
                order += 1
                for ci, val in enumerate(vals):
                    lines.append(_mk_hline(order, val, xs[1 + ci] + 45, ys[2 + ri] + 20, 60, 20))
                    order += 1
        else:
            xs = [50, 220, 410, 600]
            w, h = 650, 400
            skip_v = [(0, 2)]
            hdr = [
                [("分類", 2, 1), (f"第{v}期実績", 1, 2)],
                [("件数", 1, 1), ("金額", 1, 1)],
            ]
            lines = [
                _mk_hline(0, "分類", 95, 100, 60, 20),
                _mk_hline(1, f"第{v}期実績", 355, 70, 120, 20),
                _mk_hline(2, "件数", 275, 130, 60, 20),
                _mk_hline(3, "金額", 465, 130, 60, 20),
            ]
            body = []
            order = 4
            for ri, reg in enumerate(["部門A", "部門B", "部門C"]):
                vals = [str(20 + ri * 5 + v), str(300 + ri * 100)]
                body.append([(reg, 1, 1)] + [(val, 1, 1) for val in vals])
                lines.append(_mk_hline(order, reg, 85, ys[2 + ri] + 20, 80, 20))
                order += 1
                for ci, val in enumerate(vals):
                    lines.append(_mk_hline(order, val, xs[1 + ci] + 55, ys[2 + ri] + 20, 60, 20))
                    order += 1
        img = _render_cell_texts_on_gray(_draw_grid_table_image(w, h, xs, ys, skip_v=skip_v, skip_h=skip_h), lines)
        tb = XmlLayoutBlock("表組", "table", xs[0] - 8, ys[0] - 8, xs[-1] - xs[0] + 16, ys[-1] - ys[0] + 16)
        cases.append(TableBenchCase(
            f"tbl_colspan_{v+1:02d}", "colspan_header", f"colspan 多段ヘッダ表(v{v+1})", False,
            w, h, 20.0, img, lines, [tb], _html_table_from_rows(hdr, body), "html",
        ))

    for v in range(5):
        xs = [50, 200, 360, 520, 680]
        ys = [50, 110, 170, 230, 290, 350]
        w, h = 730, 400
        hdr = [
            [("種別", 2, 1), ("価格帯", 1, 2), ("備考", 2, 1)],
            [("標準", 1, 1), ("上位", 1, 1)],
        ]
        body = [
            [("ハード", 2, 1), ("モデルX", 1, 1), (str(100 + v * 10), 1, 1), ("在庫", 1, 1)],
            [("モデルY", 1, 1), (str(120 + v * 10), 1, 1), ("受注", 1, 1)],
            [("ソフト合計", 1, 2), (str(90 + v * 5), 1, 1), ("公開", 1, 1)],
        ]
        lines = [
            _mk_hline(0, "種別", 90, 100, 60, 20),
            _mk_hline(1, "価格帯", 320, 70, 80, 20),
            _mk_hline(2, "備考", 565, 100, 60, 20),
            _mk_hline(3, "標準", 250, 130, 60, 20),
            _mk_hline(4, "上位", 410, 130, 60, 20),
            _mk_hline(5, "ハード", 85, 220, 75, 20),
            _mk_hline(6, "モデルX", 230, 190, 95, 20),
            _mk_hline(7, str(100 + v * 10), 410, 190, 50, 20),
            _mk_hline(8, "在庫", 565, 190, 60, 20),
            _mk_hline(9, "モデルY", 230, 250, 95, 20),
            _mk_hline(10, str(120 + v * 10), 410, 250, 50, 20),
            _mk_hline(11, "受注", 565, 250, 60, 20),
            _mk_hline(12, "ソフト合計", 150, 310, 120, 20),
            _mk_hline(13, str(90 + v * 5), 410, 310, 50, 20),
            _mk_hline(14, "公開", 565, 310, 60, 20),
        ]
        img = _render_cell_texts_on_gray(
            _draw_grid_table_image(w, h, xs, ys, skip_v=[(0, 2), (4, 1)], skip_h=[(1, 0), (1, 3), (3, 0)]),
            lines,
        )
        tb = XmlLayoutBlock("表組", "table", xs[0] - 8, ys[0] - 8, xs[-1] - xs[0] + 16, ys[-1] - ys[0] + 16)
        cases.append(TableBenchCase(
            f"tbl_span_{v+1:02d}", "rowspan_colspan_mixed", f"rowspan+colspan 複合結合表(v{v+1})", False,
            w, h, 20.0, img, lines, [tb], _html_table_from_rows(hdr, body), "html",
        ))


def _lines_from_grid_rows(
    xs: Sequence[int],
    ys: Sequence[int],
    hdr: List[List[Tuple[str, int, int]]],
    body: List[List[Tuple[str, int, int]]],
    dx: int = 22,
    dy: int = 20,
    w: int = 80,
) -> List[StructuredLine]:
    lines: List[StructuredLine] = []
    order = 0
    for r, row in enumerate(hdr + body):
        for c, (txt, _, _) in enumerate(row):
            lines.append(_mk_hline(order, txt, xs[c] + dx, ys[r] + dy, w, 20))
            order += 1
    return lines


def _add_tbl_special_and_variants(cases: List[TableBenchCase], rng: random.Random) -> None:
    """三線表・無罫線・色帯・ダークモード・複数行・劣化表を追加する。"""
    for v in range(5):
        xs, ys, w, h = [60, 260, 440, 620], [60, 120, 180, 240, 300], 680, 360
        img = np.full((h, w), 255, dtype=np.uint8)
        for rl in (0, 1, 4):
            cv2.line(img, (xs[0], ys[rl]), (xs[-1], ys[rl]), 0, 2)
        hdr = [[("手法", 1, 1), ("精度", 1, 1), ("時間ms", 1, 1)]]
        body = [
            [(f"手法A{v}", 1, 1), (f"0.{80+v}", 1, 1), (str(12 + v), 1, 1)],
            [(f"手法B{v}", 1, 1), (f"0.{85+v}", 1, 1), (str(18 + v), 1, 1)],
            [(f"手法C{v}", 1, 1), (f"0.{91+v}", 1, 1), (str(15 + v), 1, 1)],
        ]
        lines = _lines_from_grid_rows(xs, ys, hdr, body, dx=24)
        img = _render_cell_texts_on_gray(img, lines)
        tb = XmlLayoutBlock("表組", "table", xs[0] - 8, ys[0] - 8, xs[-1] - xs[0] + 16, ys[-1] - ys[0] + 16)
        cases.append(TableBenchCase(
            f"tbl_three_{v+1:02d}", "semi_ruled_three_line", f"三線表(v{v+1})", False,
            w, h, 20.0, img, lines, [tb], _html_table_from_rows(hdr, body), "gfm",
        ))

    for v in range(5):
        xs, ys, w, h = [60, 260, 440, 620], [60, 118, 176, 234, 292], 680, 350
        hdr = [[("項目", 1, 1), ("前期", 1, 1), ("当期", 1, 1)]]
        body = [
            [("売上高", 1, 1), (str(1000 + v * 50), 1, 1), (str(1150 + v * 60), 1, 1)],
            [("営業費", 1, 1), (str(720 + v * 20), 1, 1), (str(760 + v * 25), 1, 1)],
            [("利益額", 1, 1), (str(280 + v * 30), 1, 1), (str(390 + v * 35), 1, 1)],
        ]
        lines = _lines_from_grid_rows(xs, ys, hdr, body, dx=20, dy=18)
        img = _render_cell_texts_on_gray(np.full((h, w), 255, dtype=np.uint8), lines)
        cases.append(TableBenchCase(
            f"tbl_noln_{v+1:02d}", "borderless_whitespace", f"無罫線表(v{v+1})", False,
            w, h, 20.0, img, lines, [], _html_table_from_rows(hdr, body), "gfm",
        ))

    for v in range(5):
        xs, ys, w, h = [50, 250, 440, 630], [50, 110, 170, 230, 290, 350], 680, 400
        img = np.full((h, w), 255, dtype=np.uint8)
        img[ys[0]:ys[1], xs[0]:xs[-1]] = 200
        for r in range(1, 5):
            if r % 2 == 0:
                img[ys[r]:ys[r + 1], xs[0]:xs[-1]] = 228
        hdr = [[("サービス", 1, 1), ("月額", 1, 1), ("容量", 1, 1)]]
        body = [[(f"プラン{r}", 1, 1), (str(500 * r + v * 100), 1, 1), (f"{10*r}GB", 1, 1)] for r in range(1, 5)]
        lines = _lines_from_grid_rows(xs, ys, hdr, body, dx=24, w=90)
        img = _render_cell_texts_on_gray(img, lines)
        tb = XmlLayoutBlock("表組", "table", xs[0] - 6, ys[0] - 6, xs[-1] - xs[0] + 12, ys[-1] - ys[0] + 12)
        cases.append(TableBenchCase(
            f"tbl_zebra_{v+1:02d}", "color_band_zebra", f"色帯・交互縞表(v{v+1})", False,
            w, h, 20.0, img, lines, [tb], _html_table_from_rows(hdr, body), "gfm",
        ))

    for v in range(5):
        xs, ys, w, h = [60, 230, 400, 570], [60, 125, 190, 255], 630, 320
        hdr = [[("項目", 1, 1), ("状態", 1, 1), ("値", 1, 1)]]
        body = [[(f"センサ{v+1}", 1, 1), ("正常", 1, 1), (str(42 + v), 1, 1)], [(f"電源{v+1}", 1, 1), ("稼働", 1, 1), (str(98 - v), 1, 1)]]
        lines = _lines_from_grid_rows(xs, ys, hdr, body, dx=22, dy=22)
        img = _render_cell_texts_on_gray(_draw_grid_table_image(w, h, xs, ys, bg_color=28, line_color=225), lines, text_color=235)
        tb = XmlLayoutBlock("表組", "table", xs[0] - 8, ys[0] - 8, xs[-1] - xs[0] + 16, ys[-1] - ys[0] + 16)
        cases.append(TableBenchCase(
            f"tbl_dark_{v+1:02d}", "dark_mode_table", f"ダークモード表(v{v+1})", False,
            w, h, 20.0, img, lines, [tb], _html_table_from_rows(hdr, body), "gfm",
        ))

    for v in range(5):
        xs, ys, w, h = [50, 220, 620], [50, 115, 225, 335], 680, 390
        hdr = [[("項目", 1, 1), ("説明", 1, 1)]]
        body = [[(f"特徴{v+1}", 1, 1), ("・高速処理 ・低メモリ", 1, 1)], [("制約", 1, 1), ("・Windows専用 ・ローカル実行", 1, 1)]]
        lines = [
            _mk_hline(0, "項目", xs[0] + 25, ys[0] + 22, 60, 20),
            _mk_hline(1, "説明", xs[1] + 25, ys[0] + 22, 60, 20),
            _mk_hline(2, f"特徴{v+1}", xs[0] + 25, ys[1] + 40, 80, 20),
            _mk_hline(3, "・高速処理", xs[1] + 25, ys[1] + 24, 150, 20),
            _mk_hline(4, "・低メモリ", xs[1] + 25, ys[1] + 62, 150, 20),
            _mk_hline(5, "制約", xs[0] + 25, ys[2] + 40, 60, 20),
            _mk_hline(6, "・Windows専用", xs[1] + 25, ys[2] + 24, 180, 20),
            _mk_hline(7, "・ローカル実行", xs[1] + 25, ys[2] + 62, 180, 20),
        ]
        img = _render_cell_texts_on_gray(_draw_grid_table_image(w, h, xs, ys), lines)
        tb = XmlLayoutBlock("表組", "table", xs[0] - 8, ys[0] - 8, xs[-1] - xs[0] + 16, ys[-1] - ys[0] + 16)
        cases.append(TableBenchCase(
            f"tbl_multi_{v+1:02d}", "multiline_bullets_cell", f"セル内複数行箇条書き(v{v+1})", False,
            w, h, 20.0, img, lines, [tb], _html_table_from_rows(hdr, body), "html",
        ))

    for v in range(5):
        xs, ys, w, h = [60, 240, 420, 600], [60, 125, 190, 255], 660, 320
        hdr = [[("項目", 1, 1), ("基準値", 1, 1), ("実測値", 1, 1)]]
        body = [[(f"指標A{v}", 1, 1), ("100", 1, 1), (str(95 + v), 1, 1)], [(f"指標B{v}", 1, 1), ("200", 1, 1), (str(192 + v * 2), 1, 1)]]
        lines = _lines_from_grid_rows(xs, ys, hdr, body, dx=22, dy=22)
        img = _render_cell_texts_on_gray(_draw_grid_table_image(w, h, xs, ys, dashed=True, thickness=2), lines)
        noise = np.array([[rng.gauss(0, 8 + v * 2) for _ in range(w)] for _ in range(h)], dtype=np.float32)
        img = np.clip(img.astype(np.float32) + noise, 0, 255).astype(np.uint8)
        tb = XmlLayoutBlock("表組", "table", xs[0] - 8, ys[0] - 8, xs[-1] - xs[0] + 16, ys[-1] - ys[0] + 16)
        cases.append(TableBenchCase(
            f"tbl_noisy_{v+1:02d}", "degraded_dashed_noise", f"かすれ罫線・ノイズ表(v{v+1})", False,
            w, h, 20.0, img, lines, [tb], _html_table_from_rows(hdr, body), "gfm",
        ))


def _add_tbl_negatives(cases: List[TableBenchCase]) -> None:
    """非表（Negative）ケースを追加する。"""
    for v in range(5):
        w, h = 1200, 900
        lines: List[StructuredLine] = []
        order = 0
        if v < 3:
            for c in range(2):
                for r in range(6 + v):
                    ln = _mk_hline(order, _sample_prose(f"第{c+1}段", r + 1), 60 + c * 550, 80 + r * 36, 480, 20)
                    ln.column_id = c
                    lines.append(ln)
                    order += 1
            desc = f"非表: 2段組散文(v{v+1})"
        elif v == 3:
            for r in range(6):
                ln = _mk_hline(order, f"「これは第{r+1}回目の発言であり、通常の会話文です。」", 200, 80 + r * 44, 680, 20)
                ln.speaker_prefix = "佐藤" if r % 2 == 0 else "鈴木"
                lines.append(ln)
                order += 1
            desc = "非表: 話者付き対談"
        else:
            for r in range(6):
                ln = _mk_hline(order, f"第{r+1}章 レイアウト解析の基本 …… {10 + r * 12}", 100, 80 + r * 42, 620, 20)
                ln.is_toc_item = True
                lines.append(ln)
                order += 1
            desc = "非表: 目次項目リスト"
        img = _render_cell_texts_on_gray(np.full((h, w), 255, dtype=np.uint8), lines)
        cases.append(TableBenchCase(
            f"neg_nontbl_{v+1:02d}", "negative_non_table", desc, True,
            w, h, 20.0, img, lines, [], "", "none",
        ))


def generate_table_dataset(seed: int = 42) -> List[TableBenchCase]:
    """Track A2 の 10 カテゴリ（表 9 カテゴリ + 非表 1 カテゴリ）計 50 ケースを生成する。"""
    rng = random.Random(seed)
    cases: List[TableBenchCase] = []
    _add_tbl_simple_and_spanned(cases)
    _add_tbl_special_and_variants(cases, rng)
    _add_tbl_negatives(cases)
    return cases


# ---------------------------------------------------------------------------
# Track B: 実画像 End-to-End コーパス生成
# ---------------------------------------------------------------------------

def _apply_scan_degradation(img: Image.Image, rng: random.Random, angle_deg: float) -> Image.Image:
    """クリーン画像にスキャン相当の劣化（微小回転・低コントラスト・ノイズ・JPEG再圧縮）を付与する。"""
    arr: np.ndarray = np.array(img.convert("RGB"), dtype=np.uint8)
    h, w = arr.shape[:2]

    # 微小回転
    center = (w * 0.5, h * 0.5)
    mat = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    rotated = cv2.warpAffine(arr, mat, (w, h), flags=cv2.INTER_LINEAR, borderValue=(248, 248, 248))

    # コントラスト低下 + わずかな黄ばみ/暗さ
    arr_f = np.asarray(rotated, dtype=np.float32) * 0.90 + 18.0
    noise = np.random.default_rng(rng.randint(1, 10**6)).normal(0.0, 5.5, size=arr_f.shape)
    out_arr = np.clip(arr_f + noise, 0, 255).astype(np.uint8)

    # JPEG 圧縮劣化
    ok, buf = cv2.imencode(".jpg", cv2.cvtColor(out_arr, cv2.COLOR_RGB2BGR), [cv2.IMWRITE_JPEG_QUALITY, 74])
    if ok:
        dec = cv2.imdecode(buf, cv2.IMREAD_COLOR)
        if dec is not None:
            out_arr = np.asarray(cv2.cvtColor(dec, cv2.COLOR_BGR2RGB), dtype=np.uint8)
    return Image.fromarray(out_arr, mode="RGB")


def _draw_wrapped_text(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    max_width: int,
    line_height: int,
    fill: Tuple[int, int, int] = (20, 20, 20),
) -> int:
    """文字単位折り返しで日本語テキストを描画し、次の Y 座標を返す。"""
    cur = ""
    cy = y
    for ch in text:
        cand = cur + ch
        bbox = draw.textbbox((0, 0), cand, font=font)
        if bbox[2] - bbox[0] > max_width and cur:
            draw.text((x, cy), cur, font=font, fill=fill)
            cy += line_height
            cur = ch
        else:
            cur = cand
    if cur:
        draw.text((x, cy), cur, font=font, fill=fill)
        cy += line_height
    return cy


def _draw_vertical_line(
    draw: ImageDraw.ImageDraw,
    x: int,
    y: int,
    text: str,
    font: ImageFont.FreeTypeFont,
    step_y: int,
    fill: Tuple[int, int, int] = (20, 20, 20),
) -> None:
    """縦書き1行（句読点簡易置換）を描画する。"""
    cy = y
    for ch in text:
        draw.text((x, cy), ch, font=font, fill=fill)
        cy += step_y


def _render_table_on_canvas(
    draw: ImageDraw.ImageDraw,
    xs: Sequence[int],
    ys: Sequence[int],
    cells_spec: Sequence[Tuple[int, int, int, int, str, bool]],
    font: ImageFont.FreeTypeFont,
    bold_font: ImageFont.FreeTypeFont,
    *,
    draw_all_borders: bool = True,
    three_line: bool = False,
    zebra: bool = False,
    dark: bool = False,
    skip_v: Sequence[Tuple[int, int]] = (),
    skip_h: Sequence[Tuple[int, int]] = (),
) -> None:
    """Track B ページキャンバス上に表を描画する。"""
    n_rows = len(ys) - 1
    n_cols = len(xs) - 1
    bg = (30, 34, 42) if dark else (255, 255, 255)
    fg = (238, 242, 246) if dark else (20, 24, 32)
    border_c = (200, 210, 224) if dark else (30, 35, 45)

    draw.rectangle([xs[0], ys[0], xs[-1], ys[-1]], fill=bg)
    if zebra:
        draw.rectangle([xs[0], ys[0], xs[-1], ys[1]], fill=(205, 218, 235))
        for r in range(1, n_rows):
            if r % 2 == 0:
                draw.rectangle([xs[0], ys[r], xs[-1], ys[r + 1]], fill=(235, 240, 246))

    skip_v_set = set(skip_v)
    skip_h_set = set(skip_h)

    if three_line:
        for rl in (0, 1, n_rows):
            draw.line([(xs[0], ys[rl]), (xs[-1], ys[rl])], fill=border_c, width=3)
    elif draw_all_borders:
        for r in range(n_rows):
            for cl in range(len(xs)):
                if (r, cl) in skip_v_set:
                    continue
                draw.line([(xs[cl], ys[r]), (xs[cl], ys[r + 1])], fill=border_c, width=2)
        for rl in range(len(ys)):
            for c in range(n_cols):
                if (rl, c) in skip_h_set:
                    continue
                draw.line([(xs[c], ys[rl]), (xs[c + 1], ys[rl])], fill=border_c, width=2)

    for r, c, rs, cs, text, is_hdr in cells_spec:
        x1, y1 = xs[c], ys[r]
        x2, y2 = xs[c + cs], ys[r + rs]
        f = bold_font if is_hdr else font
        bb = draw.textbbox((0, 0), text, font=f)
        tw, th = bb[2] - bb[0], bb[3] - bb[1]
        tx = x1 + max(10, (x2 - x1 - tw) // 2) if is_hdr else x1 + 14
        ty = y1 + max(6, (y2 - y1 - th) // 2)
        draw.text((tx, ty), text, font=f, fill=fg)


def _build_e2e_clean_pages() -> List[Dict[str, Any]]:
    """Track B クリーン版 8 ページを描画し、ページメタデータ＋画像を返す。"""
    W, H = 1240, 1754
    f_title = load_font(38, bold=True)
    f_h2 = load_font(28, bold=True)
    f_body = load_font(22, bold=False)
    f_tbl = load_font(21, bold=False)
    f_tbl_b = load_font(21, bold=True)

    pages: List[Dict[str, Any]] = []

    # P1: 横書き 2 段組学術記事
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    title = "文書解析パイプラインの基礎研究"
    d.text((80, 90), title, font=f_title, fill=(15, 23, 42))
    d.line([(80, 150), (1160, 150)], fill=(100, 116, 139), width=2)
    c1 = [
        "本稿では電子書籍の自動構造化における課題を整理する。左段の先頭では研究背景を述べる。",
        "従来のOCR出力は文字を単純な行単位で返すため、多段組文書では横方向に文章が混ざる。",
        "その結果、段落の接続が失われて検索や引用が困難になる問題が広く知られている。",
        "提案手法では射影ヒストグラムと階層マスクを組み合わせて段単位の読み順を復元する。",
    ]
    c2 = [
        "右段では実験設計と評価方針を説明する。再現性を重視し合成コーパスを用いた。",
        "評価指標には順位相関と木編集距離を採用し、構造と文字の両面から定量比較を行う。",
        "また非表テキストを表と誤検出しないガード機構の効果についても個別に検証する。",
        "以上の手順により、エンジン単体と独自後処理の寄与を切り分けて評価できる。",
    ]
    y1, y2 = 210, 210
    for p in c1:
        y1 = _draw_wrapped_text(d, 80, y1, p, f_body, 500, 38) + 24
    for p in c2:
        y2 = _draw_wrapped_text(d, 660, y2, p, f_body, 500, 38) + 24
    pages.append({
        "page_id": "p01_2col_academic",
        "category": "e2e_2col",
        "image": im,
        "headings": [(1, title)],
        "anchors": ["左段の先頭では研究背景を述べる", "従来のOCR出力は文字を単純な行単位", "右段では実験設計と評価方針を説明", "以上の手順によりエンジン単体"],
        "gold_text": title + "\n" + "".join(c1) + "\n" + "".join(c2),
        "gold_tables": [],
    })

    # P2: 3 段組 ＋ 段抜き見出し
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    title = "特集：三段組レイアウトの復元"
    d.text((60, 75), title, font=f_title, fill=(15, 23, 42))
    h2 = "左二段を横断する中見出し"
    d.text((60, 165), h2, font=f_h2, fill=(30, 64, 175))
    p_c1 = "一番左の段は段抜き見出しの直下から始まる。背景知識として組版構造の特徴を整理する。"
    p_c2 = "中央の段では具体的な分割手順を解説する。ガター幅が狭い場合でも境界を推定する。"
    p_c3 = "右端の段は独立した縦長コラムとして配置される。最後に左右の比較結果をまとめる。"
    _draw_wrapped_text(d, 60, 235, p_c1, f_body, 320, 38)
    _draw_wrapped_text(d, 440, 235, p_c2, f_body, 320, 38)
    _draw_wrapped_text(d, 820, 175, p_c3, f_body, 340, 38)
    pages.append({
        "page_id": "p02_3col_span",
        "category": "e2e_3col_span",
        "image": im,
        "headings": [(1, title), (2, h2)],
        "anchors": ["左二段を横断する中見出し", "一番左の段は段抜き見出しの直下", "中央の段では具体的な分割手順", "右端の段は独立した縦長コラム"],
        "gold_text": title + "\n" + h2 + "\n" + p_c1 + "\n" + p_c2 + "\n" + p_c3,
        "gold_tables": [],
    })

    # P3: 単純格子表
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    title = "月別販売実績一覧"
    d.text((80, 90), title, font=f_title, fill=(15, 23, 42))
    lead = "以下の表は四半期ごとの商品別販売数量をまとめた単純格子表である。"
    _draw_wrapped_text(d, 80, 165, lead, f_body, 1080, 38)
    xs = [80, 350, 620, 890, 1160]
    ys = [260, 330, 400, 470, 540]
    spec = [
        (0, 0, 1, 1, "商品", True), (0, 1, 1, 1, "4月", True), (0, 2, 1, 1, "5月", True), (0, 3, 1, 1, "6月", True),
        (1, 0, 1, 1, "ノートPC", False), (1, 1, 1, 1, "120", False), (1, 2, 1, 1, "145", False), (1, 3, 1, 1, "160", False),
        (2, 0, 1, 1, "モニター", False), (2, 1, 1, 1, "85", False), (2, 2, 1, 1, "92", False), (2, 3, 1, 1, "110", False),
        (3, 0, 1, 1, "キーボード", False), (3, 1, 1, 1, "210", False), (3, 2, 1, 1, "230", False), (3, 3, 1, 1, "250", False),
    ]
    _render_table_on_canvas(d, xs, ys, spec, f_tbl, f_tbl_b)
    gold_tbl = _html_table_from_rows(
        [[("商品", 1, 1), ("4月", 1, 1), ("5月", 1, 1), ("6月", 1, 1)]],
        [
            [("ノートPC", 1, 1), ("120", 1, 1), ("145", 1, 1), ("160", 1, 1)],
            [("モニター", 1, 1), ("85", 1, 1), ("92", 1, 1), ("110", 1, 1)],
            [("キーボード", 1, 1), ("210", 1, 1), ("230", 1, 1), ("250", 1, 1)],
        ],
    )
    pages.append({
        "page_id": "p03_simple_grid_table",
        "category": "e2e_simple_table",
        "image": im,
        "headings": [(1, title)],
        "anchors": ["四半期ごとの商品別販売数量", "ノートPC", "キーボード"],
        "gold_text": title + "\n" + lead + "\n商品4月5月6月ノートPC120145160モニター8592110キーボード210230250",
        "gold_tables": [gold_tbl],
    })

    # P4: 結合セル付き財務表 (rowspan + colspan)
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    title = "部門別収支サマリー"
    d.text((80, 90), title, font=f_title, fill=(15, 23, 42))
    xs = [80, 340, 610, 880, 1150]
    ys = [220, 290, 360, 430, 500, 570]
    spec = [
        (0, 0, 2, 1, "地域", True), (0, 1, 1, 2, "2025年度", True), (0, 3, 2, 1, "評価", True),
        (1, 1, 1, 1, "売上", True), (1, 2, 1, 1, "利益", True),
        (2, 0, 2, 1, "国内", False), (2, 1, 1, 1, "東京", False), (2, 2, 1, 1, "520", False), (2, 3, 1, 1, "良好", False),
        (3, 1, 1, 1, "大阪", False), (3, 2, 1, 1, "340", False), (3, 3, 1, 1, "安定", False),
        (4, 0, 1, 2, "海外合計", False), (4, 2, 1, 1, "290", False), (4, 3, 1, 1, "成長", False),
    ]
    _render_table_on_canvas(d, xs, ys, spec, f_tbl, f_tbl_b, skip_v=[(0, 2), (4, 1)], skip_h=[(1, 0), (1, 3), (3, 0)])
    gold_tbl = _html_table_from_rows(
        [[("地域", 2, 1), ("2025年度", 1, 2), ("評価", 2, 1)], [("売上", 1, 1), ("利益", 1, 1)]],
        [
            [("国内", 2, 1), ("東京", 1, 1), ("520", 1, 1), ("良好", 1, 1)],
            [("大阪", 1, 1), ("340", 1, 1), ("安定", 1, 1)],
            [("海外合計", 1, 2), ("290", 1, 1), ("成長", 1, 1)],
        ],
    )
    pages.append({
        "page_id": "p04_merged_cell_table",
        "category": "e2e_merged_table",
        "image": im,
        "headings": [(1, title)],
        "anchors": ["2025年度", "東京", "大阪", "海外合計"],
        "gold_text": title + "\n地域2025年度評価売上利益国内東京520良好大阪340安定海外合計290成長",
        "gold_tables": [gold_tbl],
    })

    # P5: 三線表（半有線表）
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    title = "比較実験結果（三線表）"
    d.text((80, 90), title, font=f_title, fill=(15, 23, 42))
    lead = "学術論文でよく使われる縦罫線のない三線表の例を示す。"
    _draw_wrapped_text(d, 80, 165, lead, f_body, 1080, 38)
    xs = [80, 440, 800, 1160]
    ys = [260, 330, 400, 470, 540]
    spec = [
        (0, 0, 1, 1, "アルゴリズム", True), (0, 1, 1, 1, "再現率", True), (0, 2, 1, 1, "速度ms", True),
        (1, 0, 1, 1, "基準手法", False), (1, 1, 1, 1, "0.72", False), (1, 2, 1, 1, "14", False),
        (2, 0, 1, 1, "座標手法", False), (2, 1, 1, 1, "0.84", False), (2, 2, 1, 1, "19", False),
        (3, 0, 1, 1, "提案手法", False), (3, 1, 1, 1, "0.93", False), (3, 2, 1, 1, "23", False),
    ]
    _render_table_on_canvas(d, xs, ys, spec, f_tbl, f_tbl_b, draw_all_borders=False, three_line=True)
    gold_tbl = _html_table_from_rows(
        [[("アルゴリズム", 1, 1), ("再現率", 1, 1), ("速度ms", 1, 1)]],
        [
            [("基準手法", 1, 1), ("0.72", 1, 1), ("14", 1, 1)],
            [("座標手法", 1, 1), ("0.84", 1, 1), ("19", 1, 1)],
            [("提案手法", 1, 1), ("0.93", 1, 1), ("23", 1, 1)],
        ],
    )
    pages.append({
        "page_id": "p05_three_line_table",
        "category": "e2e_three_line_table",
        "image": im,
        "headings": [(1, title)],
        "anchors": ["縦罫線のない三線表", "基準手法", "提案手法"],
        "gold_text": title + "\n" + lead + "\nアルゴリズム再現率速度ms基準手法0.7214座標手法0.8419提案手法0.9323",
        "gold_tables": [gold_tbl],
    })

    # P6: 色帯・交互縞表
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    title = "料金プラン比較表"
    d.text((80, 90), title, font=f_title, fill=(15, 23, 42))
    xs = [80, 440, 800, 1160]
    ys = [220, 290, 360, 430, 500]
    spec = [
        (0, 0, 1, 1, "プラン", True), (0, 1, 1, 1, "価格", True), (0, 2, 1, 1, "保存量", True),
        (1, 0, 1, 1, "基本", False), (1, 1, 1, 1, "500円", False), (1, 2, 1, 1, "10GB", False),
        (2, 0, 1, 1, "標準", False), (2, 1, 1, 1, "1200円", False), (2, 2, 1, 1, "50GB", False),
        (3, 0, 1, 1, "上位", False), (3, 1, 1, 1, "2400円", False), (3, 2, 1, 1, "200GB", False),
    ]
    _render_table_on_canvas(d, xs, ys, spec, f_tbl, f_tbl_b, draw_all_borders=False, zebra=True)
    gold_tbl = _html_table_from_rows(
        [[("プラン", 1, 1), ("価格", 1, 1), ("保存量", 1, 1)]],
        [
            [("基本", 1, 1), ("500円", 1, 1), ("10GB", 1, 1)],
            [("標準", 1, 1), ("1200円", 1, 1), ("50GB", 1, 1)],
            [("上位", 1, 1), ("2400円", 1, 1), ("200GB", 1, 1)],
        ],
    )
    pages.append({
        "page_id": "p06_zebra_table",
        "category": "e2e_zebra_table",
        "image": im,
        "headings": [(1, title)],
        "anchors": ["プラン", "500円", "200GB"],
        "gold_text": title + "\nプラン価格保存量基本500円10GB標準1200円50GB上位2400円200GB",
        "gold_tables": [gold_tbl],
    })

    # P7: 2 段組 ＋ インライン表混在
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    title = "段組と表の混在レイアウト"
    d.text((80, 80), title, font=f_title, fill=(15, 23, 42))
    t_top = "左段の上部には導入説明を配置する。次の表で数値を示す。"
    _draw_wrapped_text(d, 80, 175, t_top, f_body, 500, 38)
    xs = [80, 250, 420, 580]
    ys = [300, 360, 420, 480]
    spec = [
        (0, 0, 1, 1, "項目", True), (0, 1, 1, 1, "前", True), (0, 2, 1, 1, "後", True),
        (1, 0, 1, 1, "件数", False), (1, 1, 1, 1, "40", False), (1, 2, 1, 1, "65", False),
        (2, 0, 1, 1, "比率", False), (2, 1, 1, 1, "52", False), (2, 2, 1, 1, "88", False),
    ]
    _render_table_on_canvas(d, xs, ys, spec, f_tbl, f_tbl_b)
    t_bot = "左段の下部では表の読み取り結果を補足して締めくくる。"
    _draw_wrapped_text(d, 80, 535, t_bot, f_body, 500, 38)
    t_r = "右段では全体の結論を述べる。表のセルが右段の本文と混ざらず、左段の正しい位置へ保たれることを確認する。"
    _draw_wrapped_text(d, 660, 175, t_r, f_body, 500, 38)
    gold_tbl = _html_table_from_rows(
        [[("項目", 1, 1), ("前", 1, 1), ("後", 1, 1)]],
        [[("件数", 1, 1), ("40", 1, 1), ("65", 1, 1)], [("比率", 1, 1), ("52", 1, 1), ("88", 1, 1)]],
    )
    pages.append({
        "page_id": "p07_2col_mixed_table",
        "category": "e2e_mixed_2col_table",
        "image": im,
        "headings": [(1, title)],
        "anchors": ["左段の上部には導入説明", "左段の下部では表の読み取り結果", "右段では全体の結論を述べる"],
        "gold_text": title + "\n" + t_top + "\n項目前後件数4065比率5288\n" + t_bot + "\n" + t_r,
        "gold_tables": [gold_tbl],
    })

    # P8: 縦書き上下 2 段組
    im = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(im)
    f_v = load_font(30, bold=False)
    top_lines = [
        "上段一行目は右端から始まる。",
        "上段二行目は続いて左へ進む。",
        "上段三行目で導入を締めくくる。",
    ]
    bot_lines = [
        "下段一行目は上段の後に読む。",
        "下段二行目で本論を展開する。",
        "下段三行目でまとめを記述する。",
    ]
    for i, ln in enumerate(top_lines):
        _draw_vertical_line(d, 1020 - i * 110, 140, ln, f_v, 38)
    d.line([(120, 860), (1120, 860)], fill=(180, 180, 180), width=1)
    for i, ln in enumerate(bot_lines):
        _draw_vertical_line(d, 1020 - i * 110, 930, ln, f_v, 38)
    pages.append({
        "page_id": "p08_vertical_2tier",
        "category": "e2e_vertical_2tier",
        "image": im,
        "headings": [],
        "anchors": ["上段一行目は右端から始まる", "上段三行目で導入を締めくくる", "下段一行目は上段の後に読む", "下段三行目でまとめを記述する"],
        "gold_text": "".join(top_lines) + "\n" + "".join(bot_lines),
        "gold_tables": [],
    })

    return pages


def generate_e2e_dataset(output_dir: str | Path, seed: int = 42) -> Path:
    """
    Track B のクリーン版 (8p) およびスキャン劣化版 (8p) の画像と manifest.json を生成する。
    """
    out = Path(output_dir)
    clean_dir = out / "clean" / "images"
    scan_dir = out / "scanned" / "images"
    clean_dir.mkdir(parents=True, exist_ok=True)
    scan_dir.mkdir(parents=True, exist_ok=True)

    rng = random.Random(seed)
    base_pages = _build_e2e_clean_pages()

    def _write_variant(variant: str, img_dir: Path, degrade: bool) -> List[Dict[str, Any]]:
        entries: List[Dict[str, Any]] = []
        for idx, page in enumerate(base_pages, start=1):
            fname = f"page_{idx:04d}_{page['page_id']}.png"
            img: Image.Image = page["image"]
            if degrade:
                angle = rng.choice([-1.1, -0.7, 0.6, 1.0, -0.9, 0.8])
                img = _apply_scan_degradation(img, rng, angle_deg=angle)
            img.save(img_dir / fname, format="PNG")
            entries.append({
                "page_id": page["page_id"],
                "variant": variant,
                "category": page["category"],
                "filename": fname,
                "headings": page["headings"],
                "anchors": page["anchors"],
                "gold_text": page["gold_text"],
                "gold_tables": page["gold_tables"],
            })
        return entries

    manifest = {
        "seed": seed,
        "variants": {
            "clean": {
                "images_dir": str(clean_dir),
                "pages": _write_variant("clean", clean_dir, degrade=False),
            },
            "scanned": {
                "images_dir": str(scan_dir),
                "pages": _write_variant("scanned", scan_dir, degrade=True),
            },
        },
    }
    manifest_path = out / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    return manifest_path
