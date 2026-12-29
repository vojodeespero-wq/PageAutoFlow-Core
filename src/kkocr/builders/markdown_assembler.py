"""
Markdown ドキュメントアセンブラ。
構造化済みのページ行リスト (StructuredLine) と非テキスト領域（図解・QRコード）を受け取り、
段落結合・見出し結合・リスト/表/目次ブロック構築・注記フラッシュを行って最終 Markdown を組み立てる。
"""
import re
from pathlib import Path
from typing import Any, List, Optional, Tuple

from kkocr.md_layout_utils import StructuredLine
from kkocr.md_text_utils import (
    RE_SECTION_HEADING,
    RE_TOC_EXPLICIT,
    SENTENCE_END_CHARS,
    STRONG_CONTINUATION_END_CHARS,
    _clean_unpaired_closing_brackets_in_text,
    _deduplicate_heading_text,
    _has_unclosed_brackets,
    _normalize_cjk_spacing,
    join_two_text_segments,
    normalize_markdown_output,
)

# QRコード挿入トリガーとなる本文キーワード
_RE_MORE_DETAIL_TRIGGER = re.compile(r"(もっと詳しく|詳しくはこちら|詳細はこちら|ホームページ|公式サイト)")


def should_merge_with_previous_paragraph(
    prev_line: Optional[StructuredLine],
    curr_line: StructuredLine,
    current_para_text: str,
    current_para_is_bold: bool,
) -> bool:
    """
    座標情報（starts_new_para / ends_para / textblock_id）と日本語文脈（文末記号・助詞継続・括弧開閉）を
    統合して、前の段落に結合すべきか（True）、新しい段落を開始すべきか（False）を判定する。
    """
    if prev_line is None or not current_para_text:
        return False

    # 話者プレフィックス、テーブル、非テキスト領域、新規リスト項目、または太字状態が変わる行は必ず新段落
    if (
        curr_line.speaker_prefix
        or curr_line.table_markdown
        or prev_line.table_markdown
        or curr_line.is_visual_region
        or prev_line.is_visual_region
        or curr_line.list_marker
        or (curr_line.is_bold_line != current_para_is_bold)
    ):
        return False

    # 前の行がリスト項目で、次の行がリストマーカーを持たない場合は、文途中の折り返し継続行のみ結合する
    if prev_line.list_marker:
        last_ch = current_para_text[-1]
        if (
            prev_line.page_idx == curr_line.page_idx
            and prev_line.textblock_id == curr_line.textblock_id
            and (last_ch not in SENTENCE_END_CHARS or _has_unclosed_brackets(current_para_text))
            and not curr_line.starts_new_para
        ):
            return True
        return False

    # 同一ページ内で明確に異なる TEXTBLOCK に移った場合
    if (
        prev_line.page_idx == curr_line.page_idx
        and prev_line.textblock_id >= 0
        and curr_line.textblock_id >= 0
        and prev_line.textblock_id != curr_line.textblock_id
    ):
        last_ch = current_para_text[-1]
        if last_ch in STRONG_CONTINUATION_END_CHARS or _has_unclosed_brackets(current_para_text):
            return True
        return False

    last_ch = current_para_text[-1]
    ends_with_sentence_punct = last_ch in SENTENCE_END_CHARS
    has_unclosed = _has_unclosed_brackets(current_para_text)

    # 1. 前の行が文末句読点（。！？）」』等）で終わっていない場合（＝文の途中）
    if not ends_with_sentence_punct or has_unclosed:
        if not curr_line.starts_new_para or last_ch in STRONG_CONTINUATION_END_CHARS or has_unclosed:
            return True

    # 2. 前の行が文末句読点で終わっている場合
    if (
        prev_line.ends_para
        or curr_line.starts_new_para
        or (
            prev_line.page_idx == curr_line.page_idx
            and prev_line.column_id != curr_line.column_id
        )
    ):
        return False

    return True


# 非テキスト領域種別ごとの Markdown alt ラベル（既存互換: figure→図解, qr→QRコード）
_VISUAL_REGION_ALT_LABELS = {
    "qr": "QRコード",
    "figure": "図解",
    "equation": "数式",
    "chemical": "化学式",
    "chart": "図表",
}


def format_visual_region_markdown(reg: Any) -> str:
    """抽出された非テキスト領域（図解・写真・数式・化学式・図表・QRコード）を Markdown 表現へ整形する。"""
    parts: List[str] = []
    if getattr(reg, "image_path", ""):
        posix_p = Path(reg.image_path).as_posix()
        kind = getattr(reg, "kind", "figure") or "figure"
        base_alt = _VISUAL_REGION_ALT_LABELS.get(kind, "図解")
        caption_hint = (getattr(reg, "caption_hint", "") or "").strip()
        alt = f"{base_alt} {caption_hint}" if caption_hint else base_alt
        parts.append(f"![{alt}]({posix_p})")
    for url_txt in getattr(reg, "qr_urls", []) or []:
        if re.match(r"^https?://", url_txt, re.IGNORECASE):
            parts.append(f"- [{url_txt}]({url_txt})")
        else:
            parts.append(f"- QR: {url_txt}")
    return "\n".join(parts)


def pop_matching_qr(
    pending_regions: List[Any],
    anchor_y: float,
    column_id: Optional[int] = None,
) -> Optional[Any]:
    """アンカー Y 座標に最も近い未出力 QR 領域を取り出す（多段組時は同一カラムを優先）。"""
    qr_cands = [r for r in pending_regions if getattr(r, "kind", "") == "qr"]
    if not qr_cands:
        return None
    if column_id is not None:
        same_col = [r for r in qr_cands if getattr(r, "column_id", 0) == column_id]
        if same_col:
            qr_cands = same_col
    best = min(qr_cands, key=lambda r: abs(r.center_y - anchor_y))
    pending_regions.remove(best)
    return best


def flush_regions_before_y(
    pending_regions: List[Any],
    curr_y: float,
    blocks: List[str],
    column_id: Optional[int] = None,
) -> None:
    """
    curr_y より上に完結している非QR図解領域を Markdown ブロックへ出力する。
    column_id が指定された場合は、そのカラムに所属する領域のみを対象とする。
    """
    if not pending_regions:
        return
    ready = [
        r
        for r in pending_regions
        if getattr(r, "kind", "") != "qr"
        and (column_id is None or getattr(r, "column_id", 0) == column_id)
        and (r.y + r.height) <= curr_y
    ]
    for r in ready:
        pending_regions.remove(r)
        md_str = format_visual_region_markdown(r)
        if md_str:
            blocks.append(md_str)


def flush_remaining_regions_for_column(
    pending_regions: List[Any],
    column_id: int,
    blocks: List[str],
) -> None:
    """指定カラムに所属する未出力の非QR領域をすべて Markdown ブロックへ出力する。"""
    if not pending_regions:
        return
    ready = [
        r
        for r in pending_regions
        if getattr(r, "kind", "") != "qr" and getattr(r, "column_id", 0) == column_id
    ]
    for r in ready:
        pending_regions.remove(r)
        md_str = format_visual_region_markdown(r)
        if md_str:
            blocks.append(md_str)


def consume_toc_block(
    page_lines: List[StructuredLine], start_idx: int, blocks: List[str]
) -> int:
    """連続する目次章見出し・目次項目を Markdown ブロックへ出力し、次のインデックスを返す。"""
    i = start_idx
    toc_block_lines: List[str] = []
    while i < len(page_lines) and (page_lines[i].is_toc_chapter or page_lines[i].is_toc_item):
        tl = page_lines[i]
        if tl.is_toc_chapter:
            if toc_block_lines:
                blocks.append("\n".join(toc_block_lines))
                toc_block_lines = []
            toc_block_lines.append(f"**{tl.text}**")
        else:
            toc_block_lines.append(f"- {tl.text}")
        i += 1
    if toc_block_lines:
        blocks.append("\n".join(toc_block_lines))
    return i


def consume_list_block(
    page_lines: List[StructuredLine], start_idx: int, blocks: List[str]
) -> int:
    """連続する箇条書き・番号付きリスト項目（折り返し継続行含む）を 1 ブロックへ出力し、次のインデックスを返す。"""
    i = start_idx
    list_items_out: List[str] = []
    while i < len(page_lines) and page_lines[i].list_marker:
        li = page_lines[i]
        item_text = li.text
        item_marker = li.list_marker
        prev_li = li
        i += 1
        while (
            i < len(page_lines)
            and not page_lines[i].list_marker
            and not page_lines[i].table_markdown
            and not page_lines[i].is_visual_region
            and page_lines[i].heading_level == 0
            and not page_lines[i].is_caption_or_note
            and not page_lines[i].is_toc_item
            and not page_lines[i].is_toc_chapter
            and not page_lines[i].speaker_prefix
            and page_lines[i].textblock_id == prev_li.textblock_id
            and (
                not item_text
                or item_text[-1] not in SENTENCE_END_CHARS
                or _has_unclosed_brackets(item_text)
            )
        ):
            item_text = join_two_text_segments(item_text, page_lines[i].text)
            prev_li = page_lines[i]
            i += 1
        item_text = _clean_unpaired_closing_brackets_in_text(item_text.strip())
        item_text = _normalize_cjk_spacing(item_text)
        list_items_out.append(f"{item_marker} {item_text}")
    if list_items_out:
        blocks.append("\n".join(list_items_out))
    return i


def consume_heading_block(
    page_lines: List[StructuredLine], start_idx: int
) -> Tuple[int, str, str]:
    """同一 TEXTBLOCK 内の連続見出し行を結合し、(次インデックス, merged_h, heading_markdown) を返す。"""
    i = start_idx
    line = page_lines[i]
    h_level = line.heading_level
    h_parts = [line.text]
    is_sparse_page = len(page_lines) <= 4
    while (
        i + 1 < len(page_lines)
        and page_lines[i + 1].heading_level == h_level
        and not page_lines[i + 1].is_toc_item
        and not page_lines[i + 1].is_toc_chapter
        and not RE_SECTION_HEADING.match(page_lines[i + 1].text)
        and not RE_TOC_EXPLICIT.match(line.text)
        and (
            is_sparse_page
            or (
                line.textblock_id >= 0
                and page_lines[i + 1].textblock_id == line.textblock_id
                and (
                    abs(min(page_lines[i + 1].width, page_lines[i + 1].height) - min(line.width, line.height)) <= 12
                    or min(min(page_lines[i + 1].width, page_lines[i + 1].height), min(line.width, line.height)) >= 24
                )
            )
        )
    ):
        i += 1
        h_parts.append(page_lines[i].text)
    joiner = "" if all(not re.search(r"[a-zA-Z0-9]$", p) for p in h_parts[:-1]) and not is_sparse_page else " "
    merged_h = _deduplicate_heading_text(joiner.join(h_parts))
    h_prefix = "#" * h_level
    return i + 1, merged_h, f"{h_prefix} {merged_h}"


class MarkdownDocumentAssembler:
    """
    ページごとの StructuredLine 列と非テキスト領域を順次受け取り、
    段落状態・注記バッファを管理しながら構造化 Markdown を構築するアセンブラ。
    """

    def __init__(
        self,
        *,
        insert_page_delimiter: bool = False,
        merge_paragraphs: bool = True,
    ) -> None:
        self.insert_page_delimiter = insert_page_delimiter
        self.merge_paragraphs = merge_paragraphs
        self.blocks: List[str] = []
        self.current_para_text: str = ""
        self.current_para_is_bold: bool = False
        self.prev_body_line: Optional[StructuredLine] = None
        self.pending_notes: List[str] = []

    def flush_notes(self) -> None:
        """保留中のキャプション・注記行を引用ブロック (> ...) として出力する。"""
        if self.pending_notes:
            note_lines = [f"> {n}" for n in self.pending_notes if n.strip()]
            if note_lines:
                self.blocks.append("\n".join(note_lines))
            self.pending_notes = []

    def flush_para(self) -> None:
        """組み立て中の段落テキストを整形して確定し、後続の保留注記もフラッシュする。"""
        text = _clean_unpaired_closing_brackets_in_text(self.current_para_text.strip())
        text = _normalize_cjk_spacing(text)
        if text:
            self.blocks.append(f"**{text}**" if self.current_para_is_bold else text)
        self.current_para_text = ""
        self.current_para_is_bold = False
        self.prev_body_line = None
        self.flush_notes()

    def emit_qr_if_triggered(
        self,
        text_to_check: str,
        anchor_y: float,
        pending_regions: List[Any],
        column_id: Optional[int] = None,
    ) -> None:
        """テキスト内に誘導キーワードが含まれていれば、最も近い未出力 QR 領域を直後に出力する。"""
        if _RE_MORE_DETAIL_TRIGGER.search(text_to_check):
            qr_reg = pop_matching_qr(pending_regions, anchor_y, column_id=column_id)
            if qr_reg is not None:
                md_str = format_visual_region_markdown(qr_reg)
                if md_str:
                    self.blocks.append(md_str)

    def _flush_para_with_qr_check(
        self,
        pending_regions: List[Any],
        fallback_y: float,
        column_id: Optional[int] = None,
    ) -> None:
        """現在の段落を確定する前にQRトリガーと座標を退避し、確定直後にQR領域を出力する。"""
        text_to_check = self.current_para_text
        prev_y = (
            float(self.prev_body_line.y)
            if self.prev_body_line is not None
            else fallback_y
        )
        prev_col = (
            self.prev_body_line.column_id
            if (column_id is not None and self.prev_body_line is not None)
            else column_id
        )
        self.flush_para()
        self.emit_qr_if_triggered(text_to_check, prev_y, pending_regions, column_id=prev_col)

    def _append_body_line(
        self,
        line: StructuredLine,
        pending_regions: List[Any],
        region_col_id: Optional[int] = None,
    ) -> None:
        """通常本文行を結合モード設定に従って出力または現段落へ追記する。"""
        if not self.merge_paragraphs:
            self.flush_notes()
            flush_regions_before_y(
                pending_regions, float(line.y), self.blocks, column_id=region_col_id
            )
            if line.speaker_prefix:
                line_str = f"**{line.speaker_prefix}**　{line.text}"
            elif line.is_bold_line:
                line_str = f"**{line.text}**"
            else:
                line_str = line.text
            self.blocks.append(line_str)
            self.emit_qr_if_triggered(
                line.text, float(line.y), pending_regions, column_id=region_col_id
            )
            return

        should_merge = should_merge_with_previous_paragraph(
            self.prev_body_line,
            line,
            self.current_para_text,
            self.current_para_is_bold,
        )
        if not should_merge:
            self._flush_para_with_qr_check(
                pending_regions, fallback_y=float(line.y), column_id=region_col_id
            )
            flush_regions_before_y(
                pending_regions, float(line.y), self.blocks, column_id=region_col_id
            )
            self.current_para_text = (
                f"**{line.speaker_prefix}**　{line.text}"
                if line.speaker_prefix
                else line.text
            )
            self.current_para_is_bold = line.is_bold_line
        else:
            self.current_para_text = join_two_text_segments(
                self.current_para_text, line.text
            )

        self.prev_body_line = line

    def _process_page_line(
        self,
        page_lines: List[StructuredLine],
        idx: int,
        pending_regions: List[Any],
        has_multi_columns: bool = False,
    ) -> int:
        """ページ内の現在位置 idx の行（または連続ブロック）を処理し、次の処理インデックスを返す。"""
        line = page_lines[idx]
        region_col_id = line.column_id if has_multi_columns else None
        if not self.current_para_text:
            flush_regions_before_y(
                pending_regions, float(line.y), self.blocks, column_id=region_col_id
            )

        # 1. 目次ページ内の章見出し・節リスト出力
        if line.is_toc_chapter or line.is_toc_item:
            self.flush_para()
            return consume_toc_block(page_lines, idx, self.blocks)

        # 2. キャプション・頭注・クレジット等の非本文ストリーム行
        if line.is_caption_or_note:
            self.pending_notes.append(line.text)
            if not self.current_para_text:
                self.flush_notes()
            return idx + 1

        # 3. 表（テーブル）ブロックの出力
        if line.table_markdown:
            self.flush_para()
            flush_regions_before_y(
                pending_regions, float(line.y), self.blocks, column_id=region_col_id
            )
            self.blocks.append(line.table_markdown)
            return idx + 1

        # 3b. 非テキスト領域（数式・化学式・図表・図解・QR）仮想行の出力
        if line.is_visual_region:
            self.flush_para()
            md_str = format_visual_region_markdown(line.visual_region)
            if md_str:
                self.blocks.append(md_str)
            return idx + 1

        # 4. 箇条書き・番号付きリストブロックの出力
        if line.list_marker:
            self.flush_para()
            flush_regions_before_y(
                pending_regions, float(line.y), self.blocks, column_id=region_col_id
            )
            return consume_list_block(page_lines, idx, self.blocks)

        # 5. 見出し行 (# / ## / ###)
        if line.heading_level > 0:
            self.flush_para()
            flush_regions_before_y(
                pending_regions, float(line.y), self.blocks, column_id=region_col_id
            )
            next_idx, merged_h, heading_md = consume_heading_block(page_lines, idx)
            self.blocks.append(heading_md)
            self.emit_qr_if_triggered(
                merged_h, float(line.y), pending_regions, column_id=region_col_id
            )
            return next_idx

        # 6. 通常本文行
        self._append_body_line(line, pending_regions, region_col_id=region_col_id)
        return idx + 1

    def append_page(
        self,
        page_idx: int,
        page_lines: List[StructuredLine],
        pending_regions: Optional[List[Any]] = None,
    ) -> None:
        """1ページ分の構造化行と未出力非テキスト領域をドキュメントへ追加する。"""
        if self.insert_page_delimiter:
            self.flush_para()
            self.blocks.append(f"--- ページ {page_idx} ---")

        regions: List[Any] = pending_regions if pending_regions is not None else []
        distinct_cols = {l.column_id for l in page_lines if not l.is_visual_region}
        has_multi_columns = len(distinct_cols) > 1
        prev_col_id: Optional[int] = None

        i = 0
        while i < len(page_lines):
            curr_col_id = page_lines[i].column_id
            if has_multi_columns and prev_col_id is not None and curr_col_id != prev_col_id:
                # 前のカラムに未出力の非QR領域が残っていれば、次カラムへ移る前にフラッシュする
                has_leftover_in_prev = any(
                    getattr(r, "kind", "") != "qr" and getattr(r, "column_id", 0) == prev_col_id
                    for r in regions
                )
                if has_leftover_in_prev:
                    self._flush_para_with_qr_check(
                        regions, fallback_y=0.0, column_id=prev_col_id
                    )
                    flush_remaining_regions_for_column(regions, prev_col_id, self.blocks)
            prev_col_id = curr_col_id
            i = self._process_page_line(
                page_lines, i, regions, has_multi_columns=has_multi_columns
            )

        if regions:
            self._flush_para_with_qr_check(
                regions,
                fallback_y=0.0,
                column_id=prev_col_id if has_multi_columns else None,
            )
            for reg in regions:
                md_str = format_visual_region_markdown(reg)
                if md_str:
                    self.blocks.append(md_str)
            regions.clear()

    def build(self) -> str:
        """保留中の最終段落・注記を確定し、正規化済みの Markdown 文字列を返す。"""
        self.flush_para()
        return normalize_markdown_output("\n\n".join(self.blocks))
