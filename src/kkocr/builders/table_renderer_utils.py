"""GFM テーブル・HTML <table> の共通安全パーサ、XHTML/テキスト変換、および画像パス解決ユーティリティ。"""

from __future__ import annotations

import html
import os
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, List, Optional, Sequence, Tuple

# GFM テーブル区切り行 (例: | --- | :---: | ---: |)
_GFM_SEP_CELL_RE = re.compile(r"^:?-{3,}:?$")

# HTML <table> 開始・終了検出（大文字小文字無視）
_HTML_TABLE_START_RE = re.compile(r"^\s*<table(?:\s[^>]*)?>", re.IGNORECASE)
_HTML_TABLE_END_RE = re.compile(r"</table\s*>", re.IGNORECASE)

# 自己終了していない <br> を XML 互換 <br/> へ正規化
_BR_TAG_RE = re.compile(r"<br\s*/?>", re.IGNORECASE)

# 許可する HTML テーブルタグ
_ALLOWED_TABLE_TAGS = frozenset({"table", "thead", "tbody", "tfoot", "tr", "th", "td", "br"})
# 中身ごと破棄する危険タグ
_DROP_CONTENT_TAGS = frozenset({"script", "style"})

# 数式・化学式系の alt テキスト判定キーワード
_EQUATION_ALT_KEYWORDS = ("数式", "化学式", "equation", "formula", "chemical")


@dataclass
class ParsedTableCell:
    """テーブルの単一セルを表す共通中間表現。"""

    text: str
    is_header: bool = False
    colspan: int = 1
    rowspan: int = 1
    images: List[Tuple[str, str]] = field(default_factory=list)  # (src, alt) のリスト


@dataclass
class ParsedTableRow:
    """テーブルの 1 行を表す共通中間表現。"""

    cells: List[ParsedTableCell] = field(default_factory=list)
    is_header_row: bool = False


@dataclass
class ParsedTable:
    """GFM / HTML テーブル共通の中間表現。"""

    rows: List[ParsedTableRow] = field(default_factory=list)
    has_header: bool = False
    source_kind: str = "gfm"  # "gfm" または "html"

    @property
    def num_rows(self) -> int:
        return len(self.rows)

    @property
    def num_cols(self) -> int:
        """colspan / rowspan を考慮したグリッド列数を算出する。"""
        if not self.rows:
            return 0
        occupied: set[Tuple[int, int]] = set()
        max_cols = 0
        for r_idx, row in enumerate(self.rows):
            c_idx = 0
            for cell in row.cells:
                while (r_idx, c_idx) in occupied:
                    c_idx += 1
                cs = max(1, cell.colspan)
                rs = max(1, cell.rowspan)
                for dr in range(rs):
                    for dc in range(cs):
                        occupied.add((r_idx + dr, c_idx + dc))
                c_idx += cs
                if c_idx > max_cols:
                    max_cols = c_idx
        return max_cols


def is_equation_alt(alt_text: str) -> bool:
    """画像の alt テキストが数式・化学式系かどうかを判定する。"""
    low = (alt_text or "").strip().lower()
    if not low:
        return False
    return any(kw in low for kw in _EQUATION_ALT_KEYWORDS)


def resolve_image_path(img_src: str, base_dir: Optional[str] = None) -> Optional[str]:
    """
    Markdown 内の画像パスを実ファイルパスへ解決する。
    そのまま存在しない場合は base_dir およびその親ディレクトリをフォールバック探索する。
    """
    src = (img_src or "").strip()
    if not src:
        return None

    # URL 形式はローカルファイル対象外
    if src.lower().startswith(("http://", "https://", "data:")):
        return None

    if os.path.isfile(src):
        return src

    if base_dir:
        base_path = Path(base_dir)
        candidates = [
            base_path / src,
            base_path.parent / src,
        ]
        # Windows / POSIX 区切り混在を正規化
        normalized_src = src.replace("\\", "/")
        if normalized_src != src:
            candidates.extend([base_path / normalized_src, base_path.parent / normalized_src])

        for cand in candidates:
            try:
                if cand.is_file():
                    return str(cand)
            except OSError:
                continue

    return None


def _split_gfm_cells(line: str) -> List[str]:
    """GFM テーブルの 1 行をセル文字列リストへ分割する（エスケープ \\| に対応）。"""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith(r"\|"):
        s = s[:-1]

    cells: List[str] = []
    buf: List[str] = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "\\" and i + 1 < n and s[i + 1] == "|":
            buf.append("|")
            i += 2
            continue
        if s[i] == "|":
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(s[i])
        i += 1
    cells.append("".join(buf).strip())
    return cells


def is_gfm_table_separator(line: str) -> bool:
    """GFM テーブルの区切り行（例: | --- | :---: |）かどうかを判定する。"""
    s = line.strip()
    if "|" not in s:
        return False
    cells = _split_gfm_cells(s)
    if not cells:
        return False
    return all(bool(_GFM_SEP_CELL_RE.match(c)) for c in cells)


def is_gfm_table_row(line: str) -> bool:
    """GFM テーブルのデータ/ヘッダ行候補かどうかを判定する。"""
    s = line.strip()
    if not s or "|" not in s:
        return False
    return len(_split_gfm_cells(s)) >= 1


def parse_gfm_table(lines: Sequence[str]) -> Optional[ParsedTable]:
    """GFM テーブル行群を ParsedTable へパースする。"""
    if len(lines) < 2:
        return None
    if not is_gfm_table_row(lines[0]) or not is_gfm_table_separator(lines[1]):
        return None

    header_raw = _split_gfm_cells(lines[0])
    sep_raw = _split_gfm_cells(lines[1])
    num_cols = max(len(header_raw), len(sep_raw))
    if num_cols == 0:
        return None

    def _normalize_cell_text(raw: str) -> str:
        # GFM セル内の <br> / <br/> を改行へ正規化
        text = _BR_TAG_RE.sub("\n", raw)
        return html.unescape(text).strip()

    def _pad_cells(raw_cells: List[str], is_header: bool) -> List[ParsedTableCell]:
        padded = list(raw_cells[:num_cols]) + [""] * max(0, num_cols - len(raw_cells))
        return [
            ParsedTableCell(text=_normalize_cell_text(c), is_header=is_header)
            for c in padded
        ]

    rows: List[ParsedTableRow] = [
        ParsedTableRow(cells=_pad_cells(header_raw, is_header=True), is_header_row=True)
    ]
    for data_line in lines[2:]:
        if not is_gfm_table_row(data_line):
            break
        raw_cells = _split_gfm_cells(data_line)
        rows.append(ParsedTableRow(cells=_pad_cells(raw_cells, is_header=False), is_header_row=False))

    return ParsedTable(rows=rows, has_header=True, source_kind="gfm")


def is_html_table_start(line: str) -> bool:
    """行が HTML <table> の開始タグで始まるかを判定する。"""
    return bool(_HTML_TABLE_START_RE.match(line or ""))


def is_html_table_end(line: str) -> bool:
    """行に HTML </table> 終了タグが含まれるかを判定する。"""
    return bool(_HTML_TABLE_END_RE.search(line or ""))


def _local_tag_name(tag: str) -> str:
    """XML 名前空間を除いた小文字タグ名を返す。"""
    if "}" in tag:
        tag = tag.split("}", 1)[1]
    return tag.lower()


def _parse_positive_span(raw_val: Optional[str]) -> int:
    """colspan / rowspan 属性値を安全な正の整数（1〜100）へ変換する。"""
    if raw_val is None:
        return 1
    try:
        val = int(str(raw_val).strip())
        if val < 1:
            return 1
        return min(val, 100)
    except (TypeError, ValueError):
        return 1


def _extract_cell_text_and_images(cell_elem: ET.Element) -> Tuple[str, List[Tuple[str, str]]]:
    """<th>/<td> 要素内のテキスト・<br/>・<img src alt/> を安全に抽出する（script/style は除外）。"""
    parts: List[str] = []
    images: List[Tuple[str, str]] = []

    def _walk(elem: ET.Element, is_root: bool = False) -> None:
        tag = _local_tag_name(str(elem.tag))
        if not is_root and tag in _DROP_CONTENT_TAGS:
            return
        if not is_root and tag == "br":
            parts.append("\n")
            return
        if not is_root and tag == "img":
            attrs_lower = {k.lower(): v for k, v in elem.attrib.items()}
            src = str(attrs_lower.get("src", "") or "").strip()
            alt = str(attrs_lower.get("alt", "") or "").strip()
            if src:
                images.append((src, alt))
            return
        if elem.text:
            parts.append(elem.text)
        for child in list(elem):
            _walk(child, is_root=False)
            if child.tail:
                parts.append(child.tail)

    _walk(cell_elem, is_root=True)
    raw = "".join(parts)
    # 各行の前後空白を整えつつ改行構造を保持
    cleaned_lines = [ln.strip() for ln in raw.splitlines()]
    return "\n".join(ln for ln in cleaned_lines if ln or len(cleaned_lines) == 1).strip(), images


def _sanitize_xml_tag_case(html_text: str) -> str:
    """HTML タグ名を小文字化し、<br> を <br/> に揃えて XML パース前処理を行う。"""
    text = _BR_TAG_RE.sub("<br/>", html_text.strip())

    def _lower_tag(match: re.Match[str]) -> str:
        slash = match.group(1) or ""
        name = match.group(2).lower()
        rest = match.group(3) or ""
        return f"<{slash}{name}{rest}>"

    return re.sub(r"<(/?)([A-Za-z][A-Za-z0-9]*)([^>]*)>", _lower_tag, text)


def parse_html_table(html_text: str) -> Optional[ParsedTable]:
    """
    HTML <table> 文字列を well-formed 検証・サニタイズして ParsedTable へ変換する。
    不正な XML や空テーブルの場合は None を返す。
    """
    if not html_text or not html_text.strip():
        return None

    normalized = _sanitize_xml_tag_case(html_text)
    try:
        root = ET.fromstring(normalized)
    except ET.ParseError:
        return None

    if _local_tag_name(str(root.tag)) != "table":
        return None

    rows: List[ParsedTableRow] = []
    has_header = False

    def _collect_tr(container: ET.Element, in_thead: bool) -> None:
        nonlocal has_header
        for child in list(container):
            tag = _local_tag_name(str(child.tag))
            if tag in _DROP_CONTENT_TAGS:
                continue
            if tag == "thead":
                _collect_tr(child, in_thead=True)
            elif tag in ("tbody", "tfoot"):
                _collect_tr(child, in_thead=False)
            elif tag == "tr":
                cells: List[ParsedTableCell] = []
                for cell_el in list(child):
                    c_tag = _local_tag_name(str(cell_el.tag))
                    if c_tag not in ("th", "td"):
                        continue
                    # 許可属性は colspan / rowspan のみ（大小文字無視で取得）
                    attrs_lower = {k.lower(): v for k, v in cell_el.attrib.items()}
                    colspan = _parse_positive_span(attrs_lower.get("colspan"))
                    rowspan = _parse_positive_span(attrs_lower.get("rowspan"))
                    is_th = in_thead or (c_tag == "th")
                    cell_text, cell_images = _extract_cell_text_and_images(cell_el)
                    cells.append(
                        ParsedTableCell(
                            text=cell_text,
                            is_header=is_th,
                            colspan=colspan,
                            rowspan=rowspan,
                            images=cell_images,
                        )
                    )
                if cells:
                    row_is_header = in_thead or all(c.is_header for c in cells)
                    if row_is_header:
                        has_header = True
                    rows.append(ParsedTableRow(cells=cells, is_header_row=row_is_header))

    _collect_tr(root, in_thead=False)
    if not rows:
        return None

    return ParsedTable(rows=rows, has_header=has_header, source_kind="html")


def parse_any_table_block(
    lines: Sequence[str], start_idx: int
) -> Tuple[Optional[ParsedTable], int]:
    """
    lines[start_idx] から始まる HTML <table> ブロックまたは GFM テーブルブロックを検出し、
    (ParsedTable, 次の未消費行インデックス) を返す。
    テーブルでない場合は (None, start_idx) を返す。
    """
    n = len(lines)
    if start_idx >= n:
        return None, start_idx

    first_line = lines[start_idx]

    # 1. HTML <table> ブロックの検出
    if is_html_table_start(first_line):
        buf = [first_line]
        end_idx = start_idx + 1
        if not is_html_table_end(first_line):
            found_end = False
            while end_idx < n:
                buf.append(lines[end_idx])
                if is_html_table_end(lines[end_idx]):
                    found_end = True
                    end_idx += 1
                    break
                end_idx += 1
            if not found_end:
                return None, start_idx

        parsed = parse_html_table("\n".join(buf))
        if parsed is not None:
            return parsed, end_idx
        return None, start_idx

    # 2. GFM テーブルブロックの検出（先頭行 + 区切り行が必須）
    if start_idx + 1 < n and is_gfm_table_row(first_line) and is_gfm_table_separator(lines[start_idx + 1]):
        end_idx = start_idx + 2
        while end_idx < n and is_gfm_table_row(lines[end_idx]):
            end_idx += 1
        parsed = parse_gfm_table(lines[start_idx:end_idx])
        if parsed is not None:
            return parsed, end_idx

    return None, start_idx


def render_table_to_xhtml(
    table: ParsedTable,
    inline_formatter: Optional[Callable[[str], str]] = None,
) -> str:
    """
    ParsedTable を EPUB 3.0 互換の整形式 XHTML <table> 文字列へレンダリングする。
    許可タグ (table/thead/tbody/tr/th/td/br) と許可属性 (colspan/rowspan) のみを出力する。
    """
    fmt = inline_formatter if inline_formatter is not None else (lambda s: html.escape(s, quote=True))

    header_rows: List[ParsedTableRow] = []
    body_rows: List[ParsedTableRow] = []
    # 先頭から連続するヘッダ行を <thead> へ、それ以降を <tbody> へ分類
    in_head_section = True
    for row in table.rows:
        if in_head_section and row.is_header_row:
            header_rows.append(row)
        else:
            in_head_section = False
            body_rows.append(row)

    def _render_row(row: ParsedTableRow) -> str:
        cell_parts: List[str] = []
        for cell in row.cells:
            tag = "th" if cell.is_header else "td"
            attrs: List[str] = []
            if cell.colspan > 1:
                attrs.append(f'colspan="{cell.colspan}"')
            if cell.rowspan > 1:
                attrs.append(f'rowspan="{cell.rowspan}"')
            attr_str = (" " + " ".join(attrs)) if attrs else ""
            content_parts: List[str] = []
            if cell.text:
                content_parts.extend(fmt(ln) for ln in cell.text.split("\n"))
            for img_src, img_alt in cell.images:
                esc_src = html.escape(img_src, quote=True)
                esc_alt = html.escape(img_alt or "図", quote=True)
                content_parts.append(f'<img src="{esc_src}" alt="{esc_alt}"/>')
            formatted = "<br/>".join(content_parts) if content_parts else ""
            cell_parts.append(f"<{tag}{attr_str}>{formatted}</{tag}>")
        return "    <tr>" + "".join(cell_parts) + "</tr>"

    out: List[str] = ["<table>"]
    if header_rows:
        out.append("  <thead>")
        for r in header_rows:
            out.append(_render_row(r))
        out.append("  </thead>")
    if body_rows:
        out.append("  <tbody>")
        for r in body_rows:
            out.append(_render_row(r))
        out.append("  </tbody>")
    out.append("</table>")
    return "\n".join(out)


def render_table_to_plain_text(table: ParsedTable, col_sep: str = " | ") -> str:
    """ParsedTable をセル内容の読みやすいプレーンテキストへ展開する。"""
    out_lines: List[str] = []
    for row in table.rows:
        cell_texts: List[str] = []
        for cell in row.cells:
            # セル内改行は半角スペースで結合して 1 行に収める
            normalized = " ".join(ln.strip() for ln in cell.text.splitlines() if ln.strip())
            cell_texts.append(normalized)
        line_str = col_sep.join(cell_texts).strip()
        if line_str:
            out_lines.append(line_str)
    return "\n".join(out_lines)


def _escape_table_cell(text: str) -> str:
    """セル内テキストの改行・連続空白を正規化し、Markdown テーブル区切り記号をエスケープする。"""
    s = re.sub(r"\s+", " ", text.replace("\n", " ").replace("\r", " ")).strip()
    return s.replace("|", "\\|")


def format_markdown_table(table: Sequence[Sequence[str]], include_separator: bool = True) -> str:
    """
    2次元配列（行×列）を列幅の揃った GFM Markdown テーブル文字列へ整形する。
    (markitdown の _to_markdown_table 準拠)
    """
    if not table:
        return ""

    normalized = [
        [_escape_table_cell(cell if cell is not None else "") for cell in row]
        for row in table
    ]
    normalized = [row for row in normalized if any(cell for cell in row)]
    if not normalized:
        return ""

    num_cols = max(len(row) for row in normalized)
    if num_cols < 2:
        return ""

    padded_rows = [row + [""] * (num_cols - len(row)) for row in normalized]
    active_col_indices = [c for c in range(num_cols) if any(row[c] for row in padded_rows)]
    if len(active_col_indices) < 2:
        return ""

    filtered_rows = [[row[c] for c in active_col_indices] for row in padded_rows]
    col_count = len(active_col_indices)
    col_widths = [max(3, max(len(row[c]) for row in filtered_rows)) for c in range(col_count)]

    def fmt_row(row: List[str]) -> str:
        return "| " + " | ".join(row[c].ljust(col_widths[c]) for c in range(col_count)) + " |"

    lines = [fmt_row(filtered_rows[0])]
    if include_separator:
        lines.append("| " + " | ".join("-" * col_widths[c] for c in range(col_count)) + " |")
    for row in filtered_rows[1:]:
        lines.append(fmt_row(row))
    return "\n".join(lines)
