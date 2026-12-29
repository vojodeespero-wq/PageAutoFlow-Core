"""Markdown から EPUB 3.0 用 XHTML セクションおよび階層目次を生成するモジュール。"""

import html
import re
from pathlib import Path
from typing import List, Optional, Tuple

from kkocr.builders.table_renderer_utils import (
    ParsedTable,
    is_equation_alt,
    parse_any_table_block,
    render_table_to_xhtml,
    resolve_image_path,
)

_IMAGE_LINE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)$")
_VALID_IMAGE_EXTS = (".png", ".jpg", ".jpeg", ".webp", ".gif")


def escape_html(text: str) -> str:
    """HTML / XML 特殊文字を安全にエスケープする。"""
    return html.escape(text, quote=True)


def format_inline_markdown(text: str) -> str:
    """インラインの Markdown 記法（太字 **...** やリンク [label](url) 等）を HTML タグに変換する。"""
    escaped = escape_html(text)
    # Markdown リンク [label](https://...) -> <a href="...">label</a>
    escaped = re.sub(
        r"\[([^\]]+?)\]\((https?://[^\s)]+?)\)",
        r'<a href="\2">\1</a>',
        escaped,
    )
    # 半角 ** および全角 ＊＊ による太字
    escaped = re.sub(r"[*＊]{2}\s*(.+?)\s*[*＊]{2}", r"<strong>\1</strong>", escaped)
    return escaped


class TocItem:
    """目次項目（階層構造対応）。"""

    def __init__(self, title: str, href: str, level: int = 1):
        self.title = title
        self.href = href
        self.level = level
        self.children: List["TocItem"] = []

    def to_nav_html(self) -> str:
        """EPUB 3 nav.xhtml 用の <li> 要素を再帰的に生成する。"""
        html_str = f'<li><a href="{self.href}">{escape_html(self.title)}</a>'
        if self.children:
            html_str += "\n<ol>\n"
            for child in self.children:
                html_str += child.to_nav_html() + "\n"
            html_str += "</ol>"
        html_str += "</li>"
        return html_str

    def to_ncx_xml(self, start_order: int) -> Tuple[str, int]:
        """EPUB 2 / 従来型電子書籍リーダー互換 toc.ncx 用の <navPoint> 要素を再帰的に生成する。"""
        current_order = start_order
        p_id = f"navPoint-{current_order}"
        xml_parts = [
            f'<navPoint id="{p_id}" playOrder="{current_order}">',
            f"  <navLabel><text>{escape_html(self.title)}</text></navLabel>",
            f'  <content src="{self.href}"/>',
        ]
        next_order = current_order + 1
        for child in self.children:
            child_xml, next_order = child.to_ncx_xml(next_order)
            xml_parts.append(child_xml)
        xml_parts.append("</navPoint>")
        return "\n".join(xml_parts), next_order


def split_markdown_by_h1(markdown_text: str) -> List[Tuple[str, List[str]]]:
    """Markdown テキストを大見出し (# ...) 単位でセクション分割する。"""
    lines = markdown_text.splitlines()
    sections: List[Tuple[str, List[str]]] = []
    current_title = "はじめに"
    current_lines: List[str] = []

    for line in lines:
        stripped = line.strip()
        if stripped.startswith("# ") and not stripped.startswith("## "):
            if current_lines:
                sections.append((current_title, current_lines))
            current_title = re.sub(r"[*＊]", "", stripped.lstrip("#").strip())
            current_lines = [line]
        else:
            current_lines.append(line)

    if current_lines:
        sections.append((current_title, current_lines))

    if not sections:
        sections = [("本文", [""])]
    return sections


class XhtmlSectionRenderer:
    """単一セクションの Markdown 行群を XHTML 本文と階層目次へ変換する状態管理クラス。"""

    def __init__(
        self,
        sec_file: str,
        sec_title: str,
        h_counter: int = 0,
        image_collector: Optional[List[Tuple[str, str]]] = None,
        base_dir: Optional[str] = None,
    ):
        self.sec_file = sec_file
        self.sec_title = sec_title
        self.h_counter = h_counter
        self.image_collector = image_collector
        self.base_dir = base_dir
        self.html_parts: List[str] = []
        self.in_p = False
        self.in_ul = False
        self.in_blockquote = False
        self.sec_toc = TocItem(title=sec_title, href=sec_file, level=1)
        self.current_h2_toc: Optional[TocItem] = None

    def close_open_blocks(
        self,
        *,
        p: bool = True,
        ul: bool = True,
        blockquote: bool = True,
    ) -> None:
        """開いている段落・リスト・引用ブロックの閉じタグを出力する。"""
        if p and self.in_p:
            self.html_parts.append("</p>")
            self.in_p = False
        if ul and self.in_ul:
            self.html_parts.append("</ul>")
            self.in_ul = False
        if blockquote and self.in_blockquote:
            self.html_parts.append("</blockquote>")
            self.in_blockquote = False

    def append_heading(self, level: int, raw_heading: str) -> None:
        """見出しタグ (h1/h2/h3) を追加し、必要に応じて階層目次へ登録する。"""
        self.close_open_blocks()
        self.h_counter += 1
        anchor_id = f"h{level}_{self.h_counter}"
        h_text = format_inline_markdown(raw_heading)
        self.html_parts.append(f'<h{level} id="{anchor_id}">{h_text}</h{level}>')

        if level == 2:
            clean_title = re.sub(r"[*＊]", "", raw_heading).strip()
            self.current_h2_toc = TocItem(
                title=clean_title, href=f"{self.sec_file}#{anchor_id}", level=2
            )
            self.sec_toc.children.append(self.current_h2_toc)
        elif level == 3:
            clean_title = re.sub(r"[*＊]", "", raw_heading).strip()
            h3_toc = TocItem(
                title=clean_title, href=f"{self.sec_file}#{anchor_id}", level=3
            )
            if self.current_h2_toc is not None:
                self.current_h2_toc.children.append(h3_toc)
            else:
                self.sec_toc.children.append(h3_toc)

    def append_page_delimiter(self, line: str) -> None:
        """ページ区切り水平線を追加する。"""
        self.close_open_blocks()
        self.html_parts.append(
            f'<hr class="page-delimiter" data-page="{escape_html(line)}"/>'
        )

    def append_image(self, alt_text: str, img_src: str) -> None:
        """画像ファイルが存在する場合のみ収集リストと本文 XHTML へ追加する。"""
        self.close_open_blocks()
        if self.image_collector is None:
            return
        resolved = resolve_image_path(img_src, base_dir=self.base_dir)
        if not resolved:
            return
        ext = Path(resolved).suffix.lower() or ".png"
        if ext not in _VALID_IMAGE_EXTS:
            ext = ".png"
        fig_num = len(self.image_collector) + 1
        epub_href = f"images/fig_{fig_num:03d}{ext}"
        self.image_collector.append((resolved, epub_href))
        box_cls = "equation-box" if is_equation_alt(alt_text) else "figure-box"
        self.html_parts.append(
            f'<div class="{box_cls}"><img src="{epub_href}" alt="{escape_html(alt_text)}"/></div>'
        )

    def append_table(self, table: ParsedTable) -> None:
        """GFM / HTML テーブルを整形式 XHTML <table> として追加する。"""
        self.close_open_blocks()
        self.html_parts.append(
            render_table_to_xhtml(table, inline_formatter=format_inline_markdown)
        )

    def append_list_item(self, item_text: str) -> None:
        """箇条書き項目を追加する。"""
        self.close_open_blocks(ul=False)
        if not self.in_ul:
            self.html_parts.append('<ul class="toc-list">')
            self.in_ul = True
        li_text = format_inline_markdown(item_text)
        self.html_parts.append(f"  <li>{li_text}</li>")

    def append_blockquote(self, raw_quote: str) -> None:
        """引用ブロック内の行を追加する。"""
        self.close_open_blocks(blockquote=False)
        if not self.in_blockquote:
            self.html_parts.append('<blockquote class="ocr-note">')
            self.in_blockquote = True
        q_text = format_inline_markdown(raw_quote)
        if q_text:
            self.html_parts.append(f'  <p class="no-indent">{q_text}</p>')

    def append_paragraph_line(self, line: str) -> None:
        """通常段落の行を追加する（継続行は <br/> で結合）。"""
        self.close_open_blocks(p=False)
        inline = format_inline_markdown(line)
        starts_bold_or_quote = inline.startswith("<strong>") or line.startswith(
            ("「", "『", "（", "　")
        )
        p_cls = ' class="no-indent"' if starts_bold_or_quote else ""
        if not self.in_p:
            self.html_parts.append(f"<p{p_cls}>{inline}")
            self.in_p = True
        else:
            self.html_parts.append(f"<br/>\n{inline}")

    def process_line(self, raw_line: str) -> None:
        """1行の Markdown テキストを解析し、適切な XHTML 要素へ変換する。"""
        line = raw_line.strip()
        if not line:
            self.close_open_blocks()
            return

        if line.startswith("### "):
            self.append_heading(3, line[4:].strip())
        elif line.startswith("## "):
            self.append_heading(2, line[3:].strip())
        elif line.startswith("# "):
            self.append_heading(1, line[2:].strip())
        elif line.startswith("---") and (len(line) == 3 or "ページ" in line):
            self.append_page_delimiter(line)
        elif m_img := _IMAGE_LINE_RE.match(line):
            alt_txt = m_img.group(1).strip() or "図解"
            self.append_image(alt_txt, m_img.group(2).strip())
        elif line.startswith("- "):
            self.append_list_item(line[2:].strip())
        elif line.startswith("> ") or line == ">":
            self.append_blockquote(line[1:].strip())
        else:
            self.append_paragraph_line(line)

    def render(self, sec_lines: List[str]) -> Tuple[str, TocItem, int]:
        """セクションの全行を変換し、(XHTML文字列, セクション目次, 更新後見出しカウンタ) を返す。"""
        idx = 0
        total = len(sec_lines)
        while idx < total:
            parsed_table, next_idx = parse_any_table_block(sec_lines, idx)
            if parsed_table is not None:
                self.append_table(parsed_table)
                idx = next_idx
                continue
            self.process_line(sec_lines[idx])
            idx += 1
        self.close_open_blocks()
        return "\n".join(self.html_parts), self.sec_toc, self.h_counter


def render_markdown_to_xhtml_sections(
    markdown_text: str,
    image_collector: Optional[List[Tuple[str, str]]] = None,
    base_dir: Optional[str] = None,
) -> Tuple[List[Tuple[str, str]], List[TocItem]]:
    """
    Markdown テキストを解析し、大見出し (# ...) 単位で分割した
    (セクション見出し, XHTML本文) のリストと、
    h1, h2, h3 の階層構造を持った目次 (List[TocItem]) を生成する。
    """
    sections = split_markdown_by_h1(markdown_text)
    xhtml_sections: List[Tuple[str, str]] = []
    toc_items: List[TocItem] = []
    h_counter = 0

    for sec_idx, (sec_title, sec_lines) in enumerate(sections, 1):
        renderer = XhtmlSectionRenderer(
            sec_file=f"sec_{sec_idx:03d}.xhtml",
            sec_title=sec_title,
            h_counter=h_counter,
            image_collector=image_collector,
            base_dir=base_dir,
        )
        sec_xhtml, sec_toc, h_counter = renderer.render(sec_lines)
        xhtml_sections.append((sec_title, sec_xhtml))
        toc_items.append(sec_toc)

    return xhtml_sections, toc_items
