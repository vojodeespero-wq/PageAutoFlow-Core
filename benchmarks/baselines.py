"""
PageAutoFlow 比較ベンチマーク用 ベースライン・対象システムラッパー群

追加依存なしで実行できるベースライン群と PageAutoFlow 実装を共通形式で呼び出す。
"""
from __future__ import annotations

import copy
import sys
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

from kkocr.constants import get_bundle_dir
from kkocr.md_layout_types import StructuredLine, XmlLayoutBlock
from kkocr.md_layout_utils import PageImageContext
from kkocr.md_reading_order import reorder_page_lines
from kkocr.md_table_utils import detect_and_format_tables_with_guards


def _clone_lines(lines: List[StructuredLine]) -> List[StructuredLine]:
    """計測間の状態汚染を防ぐため StructuredLine リストを複製する。"""
    return [copy.copy(ln) for ln in lines]


def _ensure_ndlocr_on_path() -> Path:
    """ndlocr-lite/src を sys.path へ追加してパスを返す。"""
    ndl_src = (get_bundle_dir() / "ndlocr-lite" / "src").resolve()
    if str(ndl_src) not in sys.path:
        sys.path.insert(0, str(ndl_src))
    return ndl_src


# ---------------------------------------------------------------------------
# Track A1: 段組み・読み順復元
# ---------------------------------------------------------------------------

def run_reading_order_naive(
    lines: List[StructuredLine],
    page_w: int,
    page_h: int,
    is_vertical: bool,
    table_blocks: Optional[List[XmlLayoutBlock]] = None,
) -> Tuple[List[StructuredLine], Dict[int, int]]:
    """Naive 座標ソート（横書き: Y→X、縦書き: X降順→Y）。"""
    copied = _clone_lines(lines)
    if is_vertical:
        ordered = sorted(copied, key=lambda l: (-(l.x + l.width * 0.5), l.y))
    else:
        ordered = sorted(copied, key=lambda l: (l.y + l.height * 0.5, l.x))
    return ordered, {ln.order: 0 for ln in ordered}


def is_ndl_xycut_available() -> bool:
    """ndlocr-lite の標準 XY-Cut モジュールがインポート可能かを返す。"""
    _ensure_ndlocr_on_path()
    try:
        from reading_order.xy_cut.block_xy_cut import solve as _  # noqa: F401

        return True
    except ImportError:
        return False


def run_reading_order_ndl_xycut(
    lines: List[StructuredLine],
    page_w: int,
    page_h: int,
    is_vertical: bool,
    table_blocks: Optional[List[XmlLayoutBlock]] = None,
) -> Tuple[List[StructuredLine], Dict[int, int]]:
    """ndlocr-lite 同梱の標準 XY-Cut (`reading_order.xy_cut.block_xy_cut.solve`) を直接実行する。"""
    _ensure_ndlocr_on_path()
    from reading_order.xy_cut.block_xy_cut import solve as ndl_solve

    copied = _clone_lines(lines)
    if not copied:
        return [], {}

    bboxes = np.array(
        [[ln.x, ln.y, ln.x + max(1, ln.width), ln.y + max(1, ln.height)] for ln in copied],
        dtype=np.int32,
    )
    try:
        ranks = ndl_solve(bboxes, scale=1.0)
        pairs = list(zip(ranks, copied))
        pairs.sort(key=lambda item: (item[0] if item[0] >= 0 else 10**9, item[1].order))
        ordered = [ln for _, ln in pairs]
    except Exception:
        # 例外時は比較継続のため入力順を返す
        ordered = copied
    return ordered, {ln.order: 0 for ln in ordered}


def run_reading_order_pageautoflow(
    lines: List[StructuredLine],
    page_w: int,
    page_h: int,
    is_vertical: bool,
    table_blocks: Optional[List[XmlLayoutBlock]] = None,
) -> Tuple[List[StructuredLine], Dict[int, int]]:
    """PageAutoFlow 独自 H-XYCut++ (`md_reading_order.reorder_page_lines`) を実行する。"""
    copied = _clone_lines(lines)
    ordered = reorder_page_lines(
        copied,
        page_w=page_w,
        page_h=page_h,
        is_vertical=is_vertical,
        table_blocks=table_blocks,
    )
    return ordered, {ln.order: ln.column_id for ln in ordered}


# ---------------------------------------------------------------------------
# Track A2: 表復元
# ---------------------------------------------------------------------------

def _make_ctx_from_gray(gray: np.ndarray) -> PageImageContext:
    pil_img = Image.fromarray(gray.astype(np.uint8), mode="L").convert("RGB")
    return PageImageContext(pil_image=pil_img)


def run_table_plain_text(
    lines: List[StructuredLine],
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    gray_image: np.ndarray,
    table_blocks: List[XmlLayoutBlock],
) -> List[str]:
    """ベースライン1: 表復元を行わない単純テキスト連結（表出力は常に空）。"""
    return []


def run_table_coord_only(
    lines: List[StructuredLine],
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    gray_image: np.ndarray,
    table_blocks: List[XmlLayoutBlock],
) -> List[str]:
    """アブレーション: 座標ベース表復元のみ（視覚解析 OFF）。"""
    copied = _clone_lines(lines)
    res = detect_and_format_tables_with_guards(
        copied,
        page_w=page_w,
        page_h=page_h,
        baseline_thickness=baseline_thickness,
        table_blocks=None,
        page_img_ctx=None,
    )
    return [ln.table_markdown for ln in res if getattr(ln, "table_markdown", "")]


def run_table_pageautoflow_full(
    lines: List[StructuredLine],
    page_w: int,
    page_h: int,
    baseline_thickness: float,
    gray_image: np.ndarray,
    table_blocks: List[XmlLayoutBlock],
) -> List[str]:
    """PageAutoFlow フル表復元（OpenCV 視覚解析 + TableブロックROI + 座標フォールバック）。"""
    copied = _clone_lines(lines)
    with _make_ctx_from_gray(gray_image) as ctx:
        res = detect_and_format_tables_with_guards(
            copied,
            page_w=page_w,
            page_h=page_h,
            baseline_thickness=baseline_thickness,
            table_blocks=table_blocks or None,
            page_img_ctx=ctx,
        )
    return [ln.table_markdown for ln in res if getattr(ln, "table_markdown", "")]


# ---------------------------------------------------------------------------
# Track B: End-to-End 出力比較（同一 OCR 結果 XML/画像を共有）
# ---------------------------------------------------------------------------

def run_e2e_raw_ndlocr_txt(txt_path: Path) -> str:
    """素の ndlocr-lite 出力 `.txt` をそのまま読み込む。"""
    if not txt_path.exists():
        return ""
    return txt_path.read_text(encoding="utf-8", errors="replace")


def run_e2e_pageautoflow_markdown(xml_path: Path, image_path: Path, work_dir: Path) -> str:
    """1 ページ分の XML + 画像から PageAutoFlow の構造化 Markdown を生成する。"""
    import shutil
    from kkocr.markdown_builder import build_structured_markdown

    single_xml_dir = work_dir / f"xml_{xml_path.stem}"
    single_img_dir = work_dir / f"img_{xml_path.stem}"
    single_xml_dir.mkdir(parents=True, exist_ok=True)
    single_img_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(xml_path, single_xml_dir / xml_path.name)
    tables_json = xml_path.with_suffix(".tables.json")
    if tables_json.exists():
        shutil.copy2(tables_json, single_xml_dir / tables_json.name)
    shutil.copy2(image_path, single_img_dir / image_path.name)

    return build_structured_markdown(
        output_dir=str(single_xml_dir),
        image_dir=str(single_img_dir),
        insert_page_delimiter=False,
        merge_paragraphs=True,
        extract_figures=False,
    )
