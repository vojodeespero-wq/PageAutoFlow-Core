"""
PageAutoFlow - PDF しおり（アウトライン）＆論理ページ番号（PageLabels）自動生成モジュール

OCR 結果（XML）の `TYPE="タイトル本文"`・`TYPE="ノンブル"`・座標・サイズ情報を解析し、
階層構造を持った PDF しおり（Bookmark）と、紙面ノンブルに一致する論理ページ番号（/PageLabels）を自動付与する。
"""
from dataclasses import dataclass
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import xml.etree.ElementTree as ET

from PIL import Image
import pypdf
from pypdf.constants import PageLabelStyle

from kkocr.logger import get_logger
from kkocr.output_common import (
    extract_page_titles_from_markdown,
    extract_title_from_xml,
    find_matching_xml,
)

logger = get_logger("kkocr.pdf_outline")

# ローマ数字変換テーブル（1〜50程度の前付けページ想定）
_ROMAN_MAP: Dict[str, int] = {
    "i": 1,
    "v": 5,
    "x": 10,
    "l": 50,
    "c": 100,
    "d": 500,
    "m": 1000,
}

_RE_ARABIC_NOMBRE = re.compile(r"^\d{1,4}$")
_RE_ROMAN_NOMBRE = re.compile(r"^[ivxlcdm]+$", re.IGNORECASE)


@dataclass
class NombreCandidate:
    """1ページ内から検出されたノンブル（紙面ページ番号）候補"""

    page_idx: int  # 1-indexed 物理ページ番号
    raw_text: str
    value: int
    style: str  # "/D" (アラビア数字), "/r" (小文字ローマ), "/R" (大文字ローマ)
    score: float
    x: float
    y: float
    width: float
    height: float
    is_explicit_type: bool = False


@dataclass
class PageLabelRange:
    """PDF /PageLabels に設定する1区間の論理ページ番号定義"""

    start_page: int  # 0-indexed 開始物理ページ
    end_page: int  # 0-indexed 終了物理ページ
    style: Optional[str]  # "/D", "/r", "/R", None
    prefix: Optional[str] = None
    start: int = 1


@dataclass
class OutlineItem:
    """PDF しおり（アウトライン）の1エントリ"""

    page_idx: int  # 1-indexed 物理ページ番号
    title: str
    level: int = 0  # 0: 大見出し, 1: 中見出し, 2: 小見出し
    left: Optional[float] = None  # PDF座標系 X (左下原点)
    top: Optional[float] = None  # PDF座標系 Y (左下原点)
    char_size: float = 0.0


def _to_halfwidth_digits(text: str) -> str:
    """全角数字を半角数字へ変換する"""
    out = []
    for ch in text:
        cp = ord(ch)
        if 0xFF10 <= cp <= 0xFF19:
            out.append(chr(cp - 0xFEE0))
        else:
            out.append(ch)
    return "".join(out)


def _roman_to_int(roman: str) -> Optional[int]:
    """ローマ数字文字列を整数へ変換する（不正な形式は None）"""
    s = roman.lower()
    if not s or not _RE_ROMAN_NOMBRE.match(s):
        return None
    total = 0
    prev = 0
    for ch in reversed(s):
        val = _ROMAN_MAP.get(ch)
        if val is None:
            return None
        if val < prev:
            total -= val
        else:
            total += val
            prev = val
    if total <= 0 or total > 100:
        return None
    return total


def _parse_nombre_text(
    raw_text: str, is_explicit_type: bool
) -> Optional[Tuple[int, str]]:
    """
    ノンブル候補文字列から (整数値, PDFスタイル "/D" | "/r" | "/R") を抽出する。
    解析できない場合は None を返す。
    """
    if not raw_text:
        return None

    cleaned = _to_halfwidth_digits(raw_text).strip()
    # 前後の装飾記号やページ表記を除去
    cleaned = re.sub(
        r"^[\s\-―─—‐・\[\]（）()【】「」『』pP\.．]+|[\s\-―─—‐・\[\]（）()【】「」『』頁ページ]+$",
        "",
        cleaned,
    ).strip()

    if not cleaned:
        return None

    if _RE_ARABIC_NOMBRE.match(cleaned):
        val = int(cleaned)
        max_val = 9999 if is_explicit_type else 999
        if 1 <= val <= max_val:
            return val, "/D"
        return None

    if _RE_ROMAN_NOMBRE.match(cleaned):
        # 明示タイプでない場合、1文字の "I", "V", "X" などは誤爆しやすいため除外
        if not is_explicit_type and len(cleaned) < 2:
            return None
        roman_val = _roman_to_int(cleaned)
        if roman_val is not None:
            style = "/R" if cleaned.isupper() else "/r"
            return roman_val, style

    return None


def _is_edge_region(
    x: float, y: float, w: float, h: float, img_w: float, img_h: float
) -> bool:
    """ページ上下左右の余白・端領域（ノンブル配置位置）にあるかを判定する"""
    if img_w <= 0 or img_h <= 0:
        return False
    cx = x + w * 0.5
    cy = y + h * 0.5
    in_top_bottom = (cy <= img_h * 0.14) or (cy >= img_h * 0.86)
    in_left_right = (cx <= img_w * 0.12) or (cx >= img_w * 0.88)
    return in_top_bottom or in_left_right


def extract_page_nombre_candidates(
    xml_path: Optional[str],
    img_w: float,
    img_h: float,
    page_idx: int,
) -> List[NombreCandidate]:
    """
    1ページ分の OCR XML からノンブル（紙面ページ番号）候補を抽出する。
    `TYPE="ノンブル"` の BLOCK / LINE を最優先し、未付与時は端領域の短い数字を補助候補として拾う。
    """
    if not xml_path or not os.path.isfile(xml_path):
        return []

    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
    except Exception:
        return []

    explicit_line_ids: set[int] = set()
    for block_elem in root.findall(".//BLOCK"):
        b_type = (block_elem.get("TYPE") or "").strip()
        if b_type == "ノンブル":
            for child_line in block_elem.findall(".//LINE"):
                explicit_line_ids.add(id(child_line))

    candidates: List[NombreCandidate] = []
    for line_elem in root.findall(".//LINE"):
        raw_text = (line_elem.get("STRING") or "").strip()
        if not raw_text or len(raw_text) > 16:
            continue

        l_type = (line_elem.get("TYPE") or "").strip()
        is_explicit = (l_type == "ノンブル") or (id(line_elem) in explicit_line_ids)

        # ノンブル以外の明確な種別（タイトル本文・広告・ルビ）はスキップ
        if not is_explicit and l_type in ("タイトル本文", "広告文字", "ルビ"):
            continue

        try:
            lx = float(line_elem.get("X", 0))
            ly = float(line_elem.get("Y", 0))
            lw = float(line_elem.get("WIDTH", 0))
            lh = float(line_elem.get("HEIGHT", 0))
        except (TypeError, ValueError):
            continue

        if lw <= 0 or lh <= 0:
            continue

        in_edge = _is_edge_region(lx, ly, lw, lh, img_w, img_h)
        if not is_explicit and not in_edge:
            continue

        parsed = _parse_nombre_text(raw_text, is_explicit_type=is_explicit)
        if parsed is None:
            continue

        val, style = parsed
        score = 10.0 if is_explicit else 1.0
        if in_edge:
            score += 2.0
        # ページ番号らしい小さめ〜中程度の文字サイズに加点
        char_sz = min(lw, lh)
        if 6.0 <= char_sz <= max(36.0, min(img_w, img_h) * 0.04):
            score += 1.0

        candidates.append(
            NombreCandidate(
                page_idx=page_idx,
                raw_text=raw_text,
                value=val,
                style=style,
                score=score,
                x=lx,
                y=ly,
                width=lw,
                height=lh,
                is_explicit_type=is_explicit,
            )
        )

    candidates.sort(key=lambda c: -c.score)
    return candidates


def infer_page_labels(
    candidates_by_page: Dict[int, List[NombreCandidate]],
    total_pages: int,
) -> List[PageLabelRange]:
    """
    全ページのノンブル候補から整合的なオフセットを推定し、
    PDF /PageLabels に設定する論理ページ番号範囲のリストを返す。
    信頼できるノンブルが検出できない場合は空リストを返す。
    """
    if total_pages <= 0 or not candidates_by_page:
        return []

    # アラビア数字候補でオフセット投票 (offset = ノンブル値 - 0-indexed物理ページ)
    arabic_best_per_page: Dict[int, NombreCandidate] = {}
    for p_idx, cands in candidates_by_page.items():
        arabic_cands = [c for c in cands if c.style == "/D"]
        if arabic_cands:
            arabic_best_per_page[p_idx] = arabic_cands[0]

    offset_votes: Dict[int, Tuple[float, int, bool]] = {}
    for p_idx, cand in arabic_best_per_page.items():
        p0 = p_idx - 1
        offset = cand.value - p0
        prev_score, prev_cnt, prev_exp = offset_votes.get(offset, (0.0, 0, False))
        offset_votes[offset] = (
            prev_score + cand.score,
            prev_cnt + 1,
            prev_exp or cand.is_explicit_type,
        )

    chosen_offset: Optional[int] = None
    if offset_votes:
        # 1) スコア合計最大、2) 一致ページ数最大、3) オフセットが妥当な絶対値
        best_offset, (best_score, best_cnt, has_explicit) = max(
            offset_votes.items(),
            key=lambda kv: (kv[1][0], kv[1][1], -abs(kv[0])),
        )
        # 2ページ以上で一致、または明示 TYPE="ノンブル" が1ページ以上あり妥当な範囲なら採用
        if best_cnt >= 2 or (has_explicit and best_cnt >= 1):
            chosen_offset = best_offset

    # ローマ数字候補の抽出（前付け用）
    roman_best_per_page: Dict[int, NombreCandidate] = {}
    for p_idx, cands in candidates_by_page.items():
        roman_cands = [c for c in cands if c.style in ("/r", "/R")]
        if roman_cands:
            roman_best_per_page[p_idx] = roman_cands[0]

    ranges: List[PageLabelRange] = []

    if chosen_offset is not None:
        # 本編（論理ページ 1 以降）が開始する 0-indexed 物理ページ
        main_start = max(0, 1 - chosen_offset)

        if main_start > 0 and main_start <= total_pages:
            # 0ページ目は表紙扱い（複数ページかつ本編が2ページ目以降から始まる場合）
            ranges.append(
                PageLabelRange(
                    start_page=0,
                    end_page=0,
                    style=None,
                    prefix="表紙",
                    start=1,
                )
            )
            if main_start > 1:
                # 1 .. main_start - 1 の前付け区間（ローマ数字があればそのスタイル・開始番号を尊重）
                front_style = "/r"
                front_start = 1
                front_romans = [
                    (p_idx - 1, c)
                    for p_idx, c in roman_best_per_page.items()
                    if 1 <= (p_idx - 1) < main_start
                ]
                if front_romans:
                    front_romans.sort(key=lambda item: item[0])
                    first_p0, first_rc = front_romans[0]
                    front_style = first_rc.style
                    front_start = max(1, first_rc.value - (first_p0 - 1))
                ranges.append(
                    PageLabelRange(
                        start_page=1,
                        end_page=main_start - 1,
                        style=front_style,
                        prefix=None,
                        start=front_start,
                    )
                )

        if main_start < total_pages:
            ranges.append(
                PageLabelRange(
                    start_page=main_start,
                    end_page=total_pages - 1,
                    style="/D",
                    prefix=None,
                    start=main_start + chosen_offset,
                )
            )
        return ranges

    # アラビア数字が見つからず、ローマ数字のみで整合系列がある場合
    if roman_best_per_page:
        roman_votes: Dict[Tuple[str, int], Tuple[float, int]] = {}
        for p_idx, cand in roman_best_per_page.items():
            key = (cand.style, cand.value - (p_idx - 1))
            ps, pc = roman_votes.get(key, (0.0, 0))
            roman_votes[key] = (ps + cand.score, pc + 1)
        (r_style, r_offset), (_, r_cnt) = max(
            roman_votes.items(), key=lambda kv: (kv[1][0], kv[1][1])
        )
        if r_cnt >= 2 or any(c.is_explicit_type for c in roman_best_per_page.values()):
            r_start_p0 = max(0, 1 - r_offset)
            if r_start_p0 > 0 and r_start_p0 <= total_pages:
                ranges.append(PageLabelRange(0, 0, None, "表紙", 1))
                if r_start_p0 > 1:
                    ranges.append(PageLabelRange(1, r_start_p0 - 1, None, "前付", 1))
            if r_start_p0 < total_pages:
                ranges.append(
                    PageLabelRange(
                        r_start_p0,
                        total_pages - 1,
                        r_style,
                        None,
                        r_start_p0 + r_offset,
                    )
                )

    return ranges


def _to_pypdf_page_label_style(style: Optional[str]) -> Optional[PageLabelStyle]:
    """スタイル文字列を pypdf.constants.PageLabelStyle へ変換する"""
    if style == "/D":
        return PageLabelStyle.DECIMAL
    if style == "/r":
        return PageLabelStyle.LOWERCASE_ROMAN
    if style == "/R":
        return PageLabelStyle.UPPERCASE_ROMAN
    if style == "/a":
        return PageLabelStyle.LOWERCASE_LETTER
    if style == "/A":
        return PageLabelStyle.UPPERCASE_LETTER
    return None


def apply_pdf_page_labels(
    pdf_path: str,
    page_label_ranges: List[PageLabelRange],
) -> bool:
    """
    生成済み PDF に論理ページ番号（/PageLabels）を書き込む。
    既存のアウトライン（しおり）・メタデータ・PageMode はそのまま保持する。
    """
    if not page_label_ranges:
        return False

    path = Path(pdf_path)
    if not path.is_file():
        return False

    reader = pypdf.PdfReader(str(path))
    writer = pypdf.PdfWriter()
    writer.clone_document_from_reader(reader)
    if reader.metadata:
        writer.add_metadata(reader.metadata)

    for r in page_label_ranges:
        if r.start_page < 0 or r.end_page < r.start_page:
            continue
        if r.start_page >= len(reader.pages):
            continue
        end_p = min(r.end_page, len(reader.pages) - 1)
        writer.set_page_label(
            page_index_from=r.start_page,
            page_index_to=end_p,
            style=_to_pypdf_page_label_style(r.style),
            prefix=r.prefix,
            start=max(1, r.start),
        )

    temp_out = path.with_suffix(".labels.tmp.pdf")
    try:
        with open(temp_out, "wb") as f:
            writer.write(f)
        temp_out.replace(path)
        return True
    finally:
        if temp_out.exists():
            try:
                temp_out.unlink()
            except OSError:
                pass


def _trim_outline_title(text: str, max_len: int = 48) -> str:
    """しおりタイトルの装飾除去と長さ制限を行う"""
    clean = re.sub(r"[*＊#`_]+", "", text).strip()
    clean = re.sub(r"\s+", " ", clean)
    if len(clean) > max_len:
        clean = clean[: max(1, max_len - 1)] + "…"
    return clean


def _collect_page_heading_groups(
    page_lines: List[Any],
    page_idx: int,
    img_h: float,
    doc_ctx: Any,
    deduplicate_fn: Any,
    match_toc_fn: Any,
    is_noise_fn: Any,
) -> List[Dict[str, object]]:
    """1ページ分の構造化行リストから見出しグループ（座標・文字サイズ・目次照合済み）を抽出する。"""
    from kkocr.md_toc_utils import group_heading_lines

    heading_lines = [
        ln
        for ln in page_lines
        if (ln.heading_level > 0 or ln.line_type == "タイトル本文")
        and ln.line_type not in ("広告文字", "ノンブル", "柱", "ルビ")
        and not is_noise_fn(ln.text)
    ]
    if not heading_lines:
        return []

    is_sparse = len(page_lines) <= 4
    raw_groups = group_heading_lines(
        heading_lines,
        is_sparse,
        doc_ctx=doc_ctx,
        deduplicate_fn=deduplicate_fn,
        match_toc_fn=match_toc_fn,
    )
    groups: List[Dict[str, object]] = []
    for g in raw_groups:
        g_text = _trim_outline_title(g.text)
        if not g_text:
            continue
        toc_level = g.matched_toc_entry.level if g.matched_toc_entry is not None else None
        min_x = float(min(gl.x for gl in g.lines))
        min_y = float(min(gl.y for gl in g.lines))
        pdf_top = float(img_h - min_y) if img_h > 0 else None

        groups.append(
            {
                "page_idx": page_idx,
                "title": g_text,
                "char_size": g.char_size,
                "heading_level": g.heading_level if g.heading_level > 0 else 1,
                "toc_level": toc_level,
                "left": min_x,
                "top": pdf_top,
                "is_toc_page": False,
            }
        )
    return groups


def _build_fallback_outline_items(
    xml_paths: List[Optional[str]],
    page_sizes: List[Tuple[float, float]],
    toc_pages: set[int],
    markdown_text: str,
) -> List[OutlineItem]:
    """本編見出しが検出できなかった場合の従来互換ページ単位アウトラインを生成する。"""
    total_pages = len(xml_paths)
    fallback_items: List[OutlineItem] = []
    page_titles_from_md = extract_page_titles_from_markdown(markdown_text, total_pages)
    for p_idx, xml_path in enumerate(xml_paths, 1):
        if p_idx == 1:
            label = "表紙" if total_pages > 1 else "1ページ"
        elif p_idx in toc_pages:
            label = "目次"
        elif p_idx in page_titles_from_md:
            label = _trim_outline_title(page_titles_from_md[p_idx])
        else:
            xml_title = extract_title_from_xml(xml_path)
            label = _trim_outline_title(xml_title) if xml_title else f"ページ {p_idx}"
        _, img_h = page_sizes[p_idx - 1]
        fallback_items.append(
            OutlineItem(
                page_idx=p_idx,
                title=label,
                level=0,
                left=0.0,
                top=img_h if img_h > 0 else None,
            )
        )
    return fallback_items


def _build_hierarchical_outline_items(
    raw_groups: List[Dict[str, Any]],
    page_sizes: List[Tuple[float, float]],
) -> List[OutlineItem]:
    """見出しグループ群のサイズ分布と目次レベルから階層付き OutlineItem リストを構築する。"""
    total_pages = len(page_sizes)
    content_sizes = [
        float(g["char_size"])
        for g in raw_groups
        if not g.get("is_toc_page") and float(g["char_size"]) > 0
    ]
    max_sz = max(content_sizes) if content_sizes else 0.0
    min_sz = min(content_sizes) if content_sizes else 0.0
    has_size_hierarchy = max_sz > 0 and (min_sz / max_sz) < 0.85

    outline_items: List[OutlineItem] = []
    if total_pages > 1 and not any(int(g["page_idx"]) == 1 for g in raw_groups):
        _, img_h1 = page_sizes[0]
        outline_items.append(
            OutlineItem(
                page_idx=1,
                title="表紙",
                level=0,
                left=0.0,
                top=img_h1 if img_h1 > 0 else None,
            )
        )

    for g in raw_groups:
        if g.get("is_toc_page"):
            lvl = 0
        elif g.get("toc_level") is not None:
            lvl = max(0, min(2, int(g["toc_level"]) - 1))
        else:
            h_lvl = max(0, min(2, int(g["heading_level"]) - 1))
            if has_size_hierarchy and float(g["char_size"]) > 0:
                ratio = float(g["char_size"]) / max_sz
                if ratio >= 0.85:
                    sz_lvl = 0
                elif ratio >= 0.65:
                    sz_lvl = 1
                else:
                    sz_lvl = 2
                lvl = max(h_lvl, sz_lvl) if int(g["heading_level"]) > 1 else sz_lvl
            else:
                lvl = h_lvl

        outline_items.append(
            OutlineItem(
                page_idx=int(g["page_idx"]),
                title=str(g["title"]),
                level=lvl,
                left=g["left"],
                top=g["top"],
                char_size=float(g["char_size"]),
            )
        )

    return outline_items


def extract_document_outline(
    image_files: List[str],
    ocr_dir: str,
    markdown_text: str = "",
) -> List[OutlineItem]:
    """
    画像リストと OCR XML 群から、見出し行（TYPE="タイトル本文" 等）の座標・サイズを解析し、
    階層構造を持った PDF しおり（OutlineItem）リストを生成する。
    """
    total_pages = len(image_files)
    if total_pages == 0:
        return []

    xml_paths: List[Optional[str]] = []
    page_sizes: List[Tuple[float, float]] = []
    for img_path in image_files:
        xml_paths.append(find_matching_xml(img_path, ocr_dir))
        try:
            with Image.open(img_path) as im:
                page_sizes.append((float(im.size[0]), float(im.size[1])))
        except Exception:
            page_sizes.append((0.0, 0.0))

    existing_xmls = [xp for xp in xml_paths if xp and os.path.isfile(xp)]
    raw_groups: List[Dict[str, object]] = []
    toc_pages: set[int] = set()

    if existing_xmls:
        try:
            from kkocr.markdown_builder import (
                build_document_context,
                parse_page_xml_and_image,
            )
            from kkocr.md_text_utils import deduplicate_heading_text, is_non_heading_noise
            from kkocr.md_toc_utils import match_and_repair_with_toc

            doc_ctx = build_document_context(existing_xmls, None)
            toc_pages = set(doc_ctx.toc_pages)

            prev_was_toc = False
            for page_idx, (img_path, xml_path) in enumerate(zip(image_files, xml_paths), 1):
                if page_idx in toc_pages:
                    if not prev_was_toc:
                        raw_groups.append(
                            {
                                "page_idx": page_idx,
                                "title": "目次",
                                "char_size": 0.0,
                                "heading_level": 1,
                                "toc_level": 1,
                                "left": 0.0,
                                "top": page_sizes[page_idx - 1][1],
                                "is_toc_page": True,
                            }
                        )
                    prev_was_toc = True
                    continue
                prev_was_toc = False

                if not xml_path or not os.path.isfile(xml_path):
                    continue

                page_lines = parse_page_xml_and_image(
                    xml_path, img_path, page_idx=page_idx, doc_ctx=doc_ctx
                )
                if not page_lines:
                    continue

                _, img_h = page_sizes[page_idx - 1]
                raw_groups.extend(
                    _collect_page_heading_groups(
                        page_lines=page_lines,
                        page_idx=page_idx,
                        img_h=img_h,
                        doc_ctx=doc_ctx,
                        deduplicate_fn=deduplicate_heading_text,
                        match_toc_fn=match_and_repair_with_toc,
                        is_noise_fn=is_non_heading_noise,
                    )
                )
        except Exception as e:
            logger.warning("構造化アウトライン解析中に例外が発生しました: %s", e, exc_info=True)
            raw_groups = []

    if not any(not g.get("is_toc_page") for g in raw_groups):
        return _build_fallback_outline_items(xml_paths, page_sizes, toc_pages, markdown_text)

    return _build_hierarchical_outline_items(raw_groups, page_sizes)
