"""
PageAutoFlow - 高品質 Markdown レンダリング組版 PDF ビルダー

OCR で抽出・整形した Markdown テキストを、
出版物・文芸書・ビジネスレポートと同等の極めて美しいレイアウト（標準 A4 サイズ）で
清書・組版レンダリングした PDF を生成するモジュール。

【主な組版仕様】
- 縦書き（小説・文芸・対談書籍風）:
  - 美しいベタ組み（等幅グリッド配置）と黄金比の行送り (フォントサイズの約2倍)
  - JIS X 4051 準拠の禁則処理（句読点・閉じ括弧の追い込み・ぶら下げ、開き括弧の追い出し）
  - 半角英数字の縦書き正規化（数字・アルファベットの全角化で文字送りの乱れを防止）
  - 対談・インタビュー等の話者名（**名前**）を行頭ゴシック太字で強調
  - 天地左右の書籍余白バランス、小口ノンブル（ページ番号）、柱（天ヘッダー）の配置
- 横書き（資料・学術論文・レポート風）:
  - 見出しデザイン（大見出しアンダーライン、階層別マージン）
  - 段落インデント（全角1字下げ）と自然な行間（フォントサイズの約1.7倍）
  - フッター中央の端正なノンブル配置
- 表紙ページ（先頭画像存在時）:
  - キャプチャ元画像をアスペクト比を維持して中央配置し、書籍タイトルをスタイリッシュにレイアウト
"""
import html
import io
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import Image
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph, Table, TableStyle

from kkocr.builders.table_renderer_utils import (
    ParsedTable,
    is_equation_alt,
    parse_any_table_block,
    resolve_image_path,
)
from kkocr.logger import get_logger
from kkocr.output_common import (
    apply_pdf_metadata,
    collect_image_files,
    draw_personal_use_watermark_box,
    ensure_cid_fonts_registered,
    extract_title_from_markdown,
    image_to_jpeg_bytes,
)
from kkocr.security import (
    apply_pdf_protection,
    draw_pdf_traceability_stamp,
    generate_traceability_token,
)

logger = get_logger("kkocr.markdown_pdf_builder")

# JIS X 4051 準拠の禁則文字
LINE_START_FORBIDDEN = set(
    "、。，．・：；？！?!）」』］｝〉》】’”ー〜…ぁぃぅぇぉっゃゅょゎァィゥェォッャュョヮヵヶ"
)
LINE_END_FORBIDDEN = set("「『（［｛〈《【‘“")

# Markdown 画像行パターン: ![alt](path)
_IMAGE_LINE_RE = re.compile(r"^!\[([^\]]*)\]\(([^)]+)\)$")


def _ensure_cid_fonts_registered() -> None:
    """日本語 CID フォントを登録する（横書き用と縦書き用でフォント名を分離）"""
    ensure_cid_fonts_registered(include_vertical_variants=True)


def _draw_personal_use_watermark(
    pdf_canvas: canvas.Canvas,
    page_width: float,
    page_height: float = 842.0,
    token_info: Optional[Dict[str, str]] = None,
) -> None:
    """
    全ページの右下隅にトレーサビリティスタンプ（QRコード・識別子）または
    極小・極薄の「Personal Use Only」ウォーターマークを描画する。
    """
    if token_info:
        draw_pdf_traceability_stamp(pdf_canvas, page_width, page_height, token_info)
        return
    draw_personal_use_watermark_box(
        canvas_obj=pdf_canvas,
        page_w=page_width,
        margin_r=18.0,
        margin_b=14.0,
        font_size=8.5,
    )


def _draw_colophon_footer_notice(
    pdf_canvas: canvas.Canvas, page_width: float, margin_left: float = 56.0
) -> None:
    """
    最終ページの下部余白に、ページ数を増やさず控えめな奥付（私的利用限定）注意書きを描画する。
    右下隅の Personal Use Only やノンブルと重ならないよう左下余白（y=14.0）に配置。
    """
    notice_text = "※ 本データは私的使用目的で生成されました。第三者への譲渡・共有・再配布を禁じます。"
    font_name = "HeiseiMin-W3"
    font_size = 6.8

    pdf_canvas.saveState()
    try:
        pdf_canvas.setFont(font_name, font_size)
        if hasattr(pdf_canvas, "setFillAlpha"):
            pdf_canvas.setFillAlpha(0.40)
        pdf_canvas.setFillColorRGB(0.45, 0.45, 0.45)

        pdf_canvas.drawString(margin_left, 14.0, notice_text)
    finally:
        pdf_canvas.restoreState()


def _to_fullwidth_for_vertical(text: str) -> str:
    """縦書き用に半角英数字・記号を全角に変換し、グリッドの乱れを防ぐ"""
    result = []
    for ch in text:
        code = ord(ch)
        if 0x21 <= code <= 0x7E:
            result.append(chr(code + 0xFEE0))
        elif ch == " ":
            result.append("　")
        else:
            result.append(ch)
    return "".join(result)


def _break_vertical_lines(text: str, max_chars: int) -> List[str]:
    """禁則処理付き縦書き行分割アルゴリズム"""
    lines: List[str] = []
    i = 0
    n = len(text)
    while i < n:
        chunk_len = max_chars
        if i + chunk_len >= n:
            lines.append(text[i:])
            break

        # 行末禁則（開き括弧等）
        if text[i + chunk_len - 1] in LINE_END_FORBIDDEN:
            chunk_len -= 1
        # 行頭禁則（句読点・閉じ括弧等）のぶら下げ・追い込み
        elif i + chunk_len < n and text[i + chunk_len] in LINE_START_FORBIDDEN:
            chunk_len += 1

        lines.append(text[i : i + chunk_len])
        i += chunk_len

    return lines


def _extract_title(markdown_text: str, default_title: str = "PageAutoFlow ドキュメント") -> str:
    """Markdown 内の最初の大見出し (# ...) をタイトルとして抽出する"""
    for line in markdown_text.splitlines():
        line = line.strip()
        if line.startswith("# ") and not line.startswith("## "):
            t = line.lstrip("#").strip()
            if t:
                return t
    return default_title


def _split_horizontal_line(text: str, font_name: str, font_size: float, max_width: float) -> List[str]:
    """横書きの禁則処理付き行分割"""
    if not text:
        return [""]

    lines: List[str] = []
    cur = ""
    for ch in text:
        test = cur + ch
        w = pdfmetrics.stringWidth(test, font_name, font_size)
        if w > max_width and cur:
            # 行頭禁則チェック
            if ch in LINE_START_FORBIDDEN:
                # 追い込み
                lines.append(test)
                cur = ""
            elif cur[-1] in LINE_END_FORBIDDEN:
                # 行末禁則: 1文字戻して次行へ
                lines.append(cur[:-1])
                cur = cur[-1] + ch
            else:
                lines.append(cur)
                cur = ch
        else:
            cur = test
    if cur:
        lines.append(cur)
    return lines


class OutlineManager:
    """PDFアウトライン（しおり・目次）管理クラス"""

    def __init__(self, pdf_canvas: canvas.Canvas):
        self.canvas = pdf_canvas
        self.last_level = -1
        self.entry_count = 0

    def add_heading(self, title: str, target_level: int, bookmark_key: str) -> None:
        clean_title = re.sub(r"[*＊#`_]", "", title).strip()
        if not clean_title:
            return
        # ReportLab 制約: level は前回の level + 1 以下
        safe_level = min(target_level, self.last_level + 1)
        try:
            self.canvas.bookmarkPage(bookmark_key)
            self.canvas.addOutlineEntry(clean_title, bookmark_key, level=safe_level, closed=False)
            self.last_level = safe_level
            self.entry_count += 1
        except Exception as e:
            logger.warning("PDFアウトライン追加エラー: %s", e, exc_info=True)


def _parse_markdown_pdf_line(raw_line: str) -> Dict[str, Any]:
    """
    横書き・縦書き Markdown PDF 組版で共通する1行の種別・見出し階層・太字/話者・画像構造を解析する。
    """
    line = raw_line.strip()
    if not line:
        return {"kind": "blank"}
    if line.startswith("---") and (len(line) == 3 or "ページ" in line):
        return {"kind": "page_break"}

    m_img = _IMAGE_LINE_RE.match(line)
    if m_img:
        alt_txt = m_img.group(1).strip() or "図解"
        img_src = m_img.group(2).strip()
        return {
            "kind": "image",
            "alt_text": alt_txt,
            "img_src": img_src,
            "is_equation": is_equation_alt(alt_txt),
        }

    is_h = False
    is_h1 = False
    h_level = 0
    is_list_item = False
    is_quote_note = False

    if line.startswith("# ") and not line.startswith("## "):
        kind = "h1"
        h_text = line.lstrip("#").strip()
        is_h = True
        is_h1 = True
        h_level = 0
    elif line.startswith("## ") and not line.startswith("### "):
        kind = "h2"
        h_text = line.lstrip("#").strip()
        is_h = True
        h_level = 1
    elif line.startswith("### "):
        kind = "h3"
        h_text = line.lstrip("#").strip()
        is_h = True
        h_level = 2
    elif line.startswith("- "):
        kind = "list"
        h_text = line[2:].strip()
        is_list_item = True
    elif line.startswith("> ") or line == ">":
        kind = "quote"
        h_text = line[1:].strip()
        is_quote_note = True
    else:
        kind = "body"
        h_text = line

    is_bold_para = False
    has_speaker = False
    speaker_txt = ""
    match_full_bold = re.match(r"^[*＊]{2}\s*(.+?)\s*[*＊]{2}$", h_text)
    match_spk = re.match(r"^[*＊]{2}\s*([^ *＊\n]+?)\s*[*＊]{2}[　 \t]+(.+)$", h_text)
    if match_full_bold and not is_h:
        is_bold_para = True
        body_txt = match_full_bold.group(1).strip()
    elif match_spk and not is_h:
        speaker_txt = match_spk.group(1).strip()
        body_txt = re.sub(r"[*＊]{2}\s*(.+?)\s*[*＊]{2}", r"\1", match_spk.group(2).strip())
        has_speaker = True
    else:
        body_txt = re.sub(r"[*＊]{2}\s*(.+?)\s*[*＊]{2}", r"\1", h_text)

    return {
        "kind": kind,
        "h_text": h_text,
        "is_h": is_h,
        "is_h1": is_h1,
        "h_level": h_level,
        "is_list_item": is_list_item,
        "is_quote_note": is_quote_note,
        "is_bold_para": is_bold_para,
        "has_speaker": has_speaker,
        "speaker_txt": speaker_txt,
        "body_txt": body_txt,
    }


_HORIZ_LINE_METRICS: Dict[str, Tuple[float, float, float, float, bool]] = {
    # kind -> (f_size, line_height, space_before, space_after, use_heading_font)
    "h1": (17.0, 26.0, 22.0, 12.0, True),
    "h2": (13.5, 20.0, 16.0, 8.0, True),
    "h3": (11.5, 18.0, 12.0, 6.0, True),
    "list": (10.0, 16.5, 0.0, 2.0, False),
    "quote": (9.5, 15.5, 2.0, 3.0, False),
    "body": (10.5, 17.5, 0.0, 4.0, False),
}


def _load_pdf_image_for_draw(
    img_src: str,
    base_dir: Optional[str],
    max_w: float,
    max_h: float,
    is_equation: bool = False,
) -> Optional[Tuple[ImageReader, float, float]]:
    """
    画像パスを解決して読み込み、アスペクト比を維持した描画サイズ (ImageReader, draw_w, draw_h) を返す。
    数式画像は過大拡大を防ぐため上限高さ・自然スケールを適用する。
    """
    resolved = resolve_image_path(img_src, base_dir=base_dir)
    if not resolved:
        return None
    try:
        with Image.open(resolved) as im:
            im_w, im_h = im.size
            if im_w <= 0 or im_h <= 0:
                return None

            eff_max_h = min(max_h, 110.0) if is_equation else max_h
            # 数式画像はピクセル等倍以上の過大拡大を抑止（72dpi基準で最大 0.65pt/px 程度）
            max_scale = 0.65 if is_equation else 1.0
            scale = min(max_w / im_w, eff_max_h / im_h, max_scale)
            if scale <= 0:
                return None
            draw_w = max(8.0, im_w * scale)
            draw_h = max(8.0, im_h * scale)

            buf = io.BytesIO()
            save_img: Image.Image = im
            if save_img.mode not in ("RGB", "RGBA", "L"):
                save_img = save_img.convert("RGB")
            save_img.save(buf, format="PNG")
            buf.seek(0)
            return ImageReader(buf), draw_w, draw_h
    except Exception as e:
        logger.warning("組版PDF画像読み込みエラー (%s): %s", resolved, e)
        return None


def _build_reportlab_table(
    parsed_table: ParsedTable,
    max_width: float,
) -> Optional[Table]:
    """
    ParsedTable を ReportLab Platypus Table へ変換する。
    colspan / rowspan を TableStyle の SPAN コマンドへ展開し、日本語フォントで折り返し描画する。
    """
    num_rows = parsed_table.num_rows
    num_cols = parsed_table.num_cols
    if num_rows <= 0 or num_cols <= 0:
        return None

    style_header = ParagraphStyle(
        name="TblHeader",
        fontName="HeiseiKakuGo-W5",
        fontSize=8.5,
        leading=12.0,
        textColor=colors.Color(0.08, 0.08, 0.08),
        wordWrap="CJK",
    )
    style_body = ParagraphStyle(
        name="TblBody",
        fontName="HeiseiMin-W3",
        fontSize=8.5,
        leading=12.0,
        textColor=colors.Color(0.12, 0.12, 0.12),
        wordWrap="CJK",
    )

    matrix: List[List[Any]] = [["" for _ in range(num_cols)] for _ in range(num_rows)]
    occupied: set[Tuple[int, int]] = set()
    col_weights: List[float] = [2.0] * num_cols
    style_cmds: List[Any] = [
        ("GRID", (0, 0), (-1, -1), 0.5, colors.Color(0.55, 0.55, 0.55)),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]

    for r_idx, row in enumerate(parsed_table.rows):
        c_idx = 0
        for cell in row.cells:
            while c_idx < num_cols and (r_idx, c_idx) in occupied:
                c_idx += 1
            if c_idx >= num_cols:
                break

            cs = min(max(1, cell.colspan), num_cols - c_idx)
            rs = min(max(1, cell.rowspan), num_rows - r_idx)
            for dr in range(rs):
                for dc in range(cs):
                    occupied.add((r_idx + dr, c_idx + dc))

            escaped = html.escape(cell.text, quote=True).replace("\n", "<br/>")
            p_style = style_header if cell.is_header else style_body
            matrix[r_idx][c_idx] = Paragraph(escaped, p_style)

            if cs > 1 or rs > 1:
                style_cmds.append(("SPAN", (c_idx, r_idx), (c_idx + cs - 1, r_idx + rs - 1)))
            if cell.is_header:
                style_cmds.append(
                    ("BACKGROUND", (c_idx, r_idx), (c_idx + cs - 1, r_idx + rs - 1), colors.Color(0.94, 0.94, 0.94))
                )

            # 単一列セルの文字数から列幅の重みを推定
            if cs == 1:
                longest_line = max((len(ln) for ln in cell.text.splitlines()), default=0)
                col_weights[c_idx] = max(col_weights[c_idx], min(float(longest_line + 2), 28.0))

            c_idx += cs

    total_weight = sum(col_weights) or float(num_cols)
    min_col_w = min(max_width / num_cols, max(28.0, max_width / (num_cols * 2.5)))
    raw_widths = [max(min_col_w, max_width * (w / total_weight)) for w in col_weights]
    width_sum = sum(raw_widths)
    col_widths = [w * (max_width / width_sum) for w in raw_widths] if width_sum > 0 else [max_width / num_cols] * num_cols

    repeat_rows = 1 if (parsed_table.has_header and num_rows > 1 and parsed_table.rows[0].is_header_row) else 0
    rl_table = Table(matrix, colWidths=col_widths, repeatRows=repeat_rows)
    rl_table.setStyle(TableStyle(style_cmds))
    return rl_table


class _HorizontalMarkdownRenderer:
    """横書きレポート・資料風組版レンダラー。"""

    def __init__(
        self,
        pdf_canvas: canvas.Canvas,
        page_width: float,
        page_height: float,
        start_page_num: int,
        title: str,
        outline_mgr: Optional[OutlineManager],
        token_info: Optional[Dict[str, str]],
        base_dir: Optional[str],
    ) -> None:
        self.pdf_canvas = pdf_canvas
        self.page_width = page_width
        self.page_height = page_height
        self.margin_x = 56.0
        self.margin_top = 60.0
        self.margin_bottom = 60.0
        self.content_width = page_width - self.margin_x * 2
        self.max_page_h = page_height - self.margin_top - self.margin_bottom
        self.font_body = "HeiseiMin-W3"
        self.font_bold = "HeiseiKakuGo-W5"
        self.font_heading = "HeiseiKakuGo-W5"
        self.cur_page = start_page_num
        self.y = page_height - self.margin_top
        self.h_counter = 0
        self.title = title
        self.outline_mgr = outline_mgr
        self.token_info = token_info
        self.base_dir = base_dir

    def _flush_page_decorations(self, p_num: int) -> None:
        c = self.pdf_canvas
        if self.title:
            c.saveState()
            c.setFont("HeiseiMin-W3", 8.5)
            c.setFillColorRGB(0.5, 0.5, 0.5)
            c.drawString(self.margin_x, self.page_height - 38.0, self.title)
            c.setStrokeColorRGB(0.85, 0.85, 0.85)
            c.setLineWidth(0.5)
            c.line(self.margin_x, self.page_height - 43.0, self.page_width - self.margin_x, self.page_height - 43.0)
            c.restoreState()

        c.saveState()
        c.setFont("HeiseiMin-W3", 9.0)
        c.setFillColorRGB(0.4, 0.4, 0.4)
        p_str = f"- {p_num} -"
        w = pdfmetrics.stringWidth(p_str, "HeiseiMin-W3", 9.0)
        c.drawString((self.page_width - w) * 0.5, 32.0, p_str)
        c.restoreState()
        _draw_personal_use_watermark(c, self.page_width, self.page_height, self.token_info)

    def _new_page(self) -> None:
        self._flush_page_decorations(self.cur_page)
        self.pdf_canvas.showPage()
        self.cur_page += 1
        self.y = self.page_height - self.margin_top

    def _draw_table_block(self, parsed_table: Any) -> None:
        rl_table = _build_reportlab_table(parsed_table, self.content_width)
        if rl_table is None:
            return
        avail_h = self.y - self.margin_bottom
        _, th = rl_table.wrapOn(self.pdf_canvas, self.content_width, self.max_page_h)
        if th <= avail_h:
            rl_table.drawOn(self.pdf_canvas, self.margin_x, self.y - th)
            self.y -= th + 10.0
            return
        if th <= self.max_page_h:
            if self.y < self.page_height - self.margin_top - 1.0:
                self._new_page()
            rl_table.drawOn(self.pdf_canvas, self.margin_x, self.y - th)
            self.y -= th + 10.0
            return

        if avail_h < self.max_page_h * 0.35:
            self._new_page()
        pending = [rl_table]
        while pending:
            part = pending.pop(0)
            cur_avail = max(40.0, self.y - self.margin_bottom)
            _, p_h = part.wrapOn(self.pdf_canvas, self.content_width, cur_avail)
            if p_h <= cur_avail:
                part.drawOn(self.pdf_canvas, self.margin_x, self.y - p_h)
                self.y -= p_h + 10.0
                continue
            splits = part.split(self.content_width, cur_avail)
            if splits and len(splits) > 1:
                _, s0_h = splits[0].wrapOn(self.pdf_canvas, self.content_width, cur_avail)
                splits[0].drawOn(self.pdf_canvas, self.margin_x, self.y - s0_h)
                self._new_page()
                pending = list(splits[1:]) + pending
            else:
                if self.y < self.page_height - self.margin_top - 1.0:
                    self._new_page()
                _, p_h2 = part.wrapOn(self.pdf_canvas, self.content_width, self.max_page_h)
                part.drawOn(self.pdf_canvas, self.margin_x, max(self.margin_bottom, self.y - p_h2))
                self.y -= p_h2 + 10.0

    def _draw_image_line(self, parsed: Dict[str, Any]) -> None:
        is_eq = bool(parsed.get("is_equation", False))
        loaded = _load_pdf_image_for_draw(
            parsed["img_src"],
            base_dir=self.base_dir,
            max_w=self.content_width,
            max_h=self.max_page_h * (0.25 if is_eq else 0.55),
            is_equation=is_eq,
        )
        c = self.pdf_canvas
        if loaded is not None:
            ir, draw_w, draw_h = loaded
            if self.y - draw_h - 6.0 < self.margin_bottom:
                self._new_page()
            draw_x = self.margin_x + (self.content_width - draw_w) * 0.5
            draw_y = self.y - draw_h
            c.saveState()
            c.drawImage(ir, draw_x, draw_y, width=draw_w, height=draw_h, mask="auto")
            c.restoreState()
            self.y = draw_y - 10.0
            return

        if self.y - 18.0 < self.margin_bottom:
            self._new_page()
        c.saveState()
        c.setFont(self.font_body, 9.5)
        c.setFillColorRGB(0.45, 0.45, 0.45)
        c.drawString(self.margin_x, self.y - 9.5, f"[{parsed['alt_text']}]")
        c.restoreState()
        self.y -= 18.0

    @staticmethod
    def _format_display_text(parsed: Dict[str, Any]) -> str:
        body_txt = parsed["body_txt"]
        if parsed["is_h"]:
            return body_txt
        if parsed["has_speaker"]:
            return f"【{parsed['speaker_txt']}】 {body_txt}"
        if parsed["is_list_item"]:
            return f"　・{body_txt}"
        if parsed["is_quote_note"]:
            return f"　※ {body_txt}" if not body_txt.startswith("※") else f"　{body_txt}"
        if parsed["is_bold_para"] or body_txt.startswith(("　", "「", "『", "（")):
            return body_txt
        return "　" + body_txt

    def _draw_text_line(self, parsed: Dict[str, Any]) -> None:
        f_size, line_height, space_before, space_after, use_heading_font = _HORIZ_LINE_METRICS[parsed["kind"]]
        f_name = self.font_heading if use_heading_font else self.font_body
        if parsed["is_bold_para"]:
            f_name = self.font_bold
            space_before = 6.0

        disp_text = self._format_display_text(parsed)
        sub_lines = _split_horizontal_line(disp_text, f_name, f_size, self.content_width)
        needed_height = space_before + (len(sub_lines) * line_height) + space_after
        if self.y - needed_height < self.margin_bottom:
            self._new_page()

        is_h = parsed["is_h"]
        if is_h and self.outline_mgr is not None:
            bm_key = f"bm_horiz_p{self.cur_page}_{self.h_counter}"
            self.h_counter += 1
            self.outline_mgr.add_heading(parsed["h_text"], parsed["h_level"], bm_key)

        self.y -= space_before
        c = self.pdf_canvas
        for sline in sub_lines:
            c.saveState()
            if is_h:
                c.setFont(self.font_heading, f_size)
                c.setFillColorRGB(0.08, 0.08, 0.08)
                c.drawString(self.margin_x, self.y - f_size, sline)
                if parsed["is_h1"]:
                    c.setStrokeColorRGB(0.2, 0.4, 0.8)
                    c.setLineWidth(1.5)
                    c.line(self.margin_x, self.y - f_size - 4.0, self.margin_x + self.content_width, self.y - f_size - 4.0)
            else:
                c.setFont(f_name, f_size)
                c.setFillColorRGB(*(0.35, 0.35, 0.35) if parsed["is_quote_note"] else (0.12, 0.12, 0.12))
                c.drawString(self.margin_x, self.y - f_size, sline)
            c.restoreState()
            self.y -= line_height
        self.y -= space_after

    def render(self, markdown_text: str) -> int:
        lines = markdown_text.splitlines()
        idx = 0
        while idx < len(lines):
            parsed_table, next_idx = parse_any_table_block(lines, idx)
            if parsed_table is not None:
                self._draw_table_block(parsed_table)
                idx = next_idx
                continue

            parsed = _parse_markdown_pdf_line(lines[idx])
            idx += 1
            kind = parsed["kind"]
            if kind == "blank":
                self.y -= 8.0
                if self.y < self.margin_bottom + 25.0:
                    self._new_page()
            elif kind == "page_break":
                self._new_page()
            elif kind == "image":
                self._draw_image_line(parsed)
            else:
                self._draw_text_line(parsed)

        self._flush_page_decorations(self.cur_page)
        _draw_colophon_footer_notice(self.pdf_canvas, self.page_width, margin_left=self.margin_x)
        self.pdf_canvas.showPage()
        return self.cur_page + 1


def _draw_horizontal_markdown(
    pdf_canvas: canvas.Canvas,
    markdown_text: str,
    page_width: float,
    page_height: float,
    start_page_num: int = 1,
    title: str = "",
    outline_mgr: Optional[OutlineManager] = None,
    token_info: Optional[Dict[str, str]] = None,
    base_dir: Optional[str] = None,
) -> int:
    """高品質な横書きレポート・資料風組版で Markdown をレンダリングする"""
    renderer = _HorizontalMarkdownRenderer(
        pdf_canvas, page_width, page_height, start_page_num, title, outline_mgr, token_info, base_dir
    )
    return renderer.render(markdown_text)


class _VerticalMarkdownRenderer:
    """縦書き書籍（小説・文芸・対談本）風組版レンダラー。"""

    def __init__(
        self,
        pdf_canvas: canvas.Canvas,
        page_width: float,
        page_height: float,
        start_page_num: int,
        title: str,
        outline_mgr: Optional[OutlineManager],
        token_info: Optional[Dict[str, str]],
        base_dir: Optional[str],
    ) -> None:
        self.pdf_canvas = pdf_canvas
        self.page_width = page_width
        self.page_height = page_height
        self.margin_top = 80.0
        self.margin_bottom = 85.0
        self.margin_right = 58.0
        self.margin_left = 58.0
        self.content_height = page_height - self.margin_top - self.margin_bottom
        self.page_content_width = page_width - self.margin_left - self.margin_right
        self.font_body = "HeiseiMin-W3-V"
        self.font_bold = "HeiseiKakuGo-W5-V"
        self.font_horiz = "HeiseiMin-W3"
        self.font_size_body = 10.5
        self.line_pitch = 20.5
        self.vert_metrics: Dict[str, Tuple[float, float, float, float]] = {
            "h1": (15.0, 36.0, self.line_pitch * 1.5, self.line_pitch * 0.8),
            "h2": (13.0, 28.0, self.line_pitch * 1.0, self.line_pitch * 0.5),
            "h3": (11.5, 24.0, self.line_pitch * 0.7, self.line_pitch * 0.3),
            "list": (10.0, 18.5, 0.0, 0.0),
            "quote": (9.5, 17.5, self.line_pitch * 0.2, self.line_pitch * 0.2),
            "body": (self.font_size_body, self.line_pitch, 0.0, 0.0),
        }
        self.cur_page = start_page_num
        self.cur_x = page_width - self.margin_right
        self.h_counter = 0
        self.title = title
        self.outline_mgr = outline_mgr
        self.token_info = token_info
        self.base_dir = base_dir

    def _flush_page_decorations(self, p_num: int) -> None:
        c = self.pdf_canvas
        if self.title:
            c.saveState()
            c.setFont(self.font_horiz, 8.0)
            c.setFillColorRGB(0.5, 0.5, 0.5)
            t_w = pdfmetrics.stringWidth(self.title, self.font_horiz, 8.0)
            c.drawString(self.page_width - self.margin_right - t_w, self.page_height - 38.0, self.title)
            c.setStrokeColorRGB(0.88, 0.88, 0.88)
            c.setLineWidth(0.4)
            c.line(self.margin_left, self.page_height - 44.0, self.page_width - self.margin_right, self.page_height - 44.0)
            c.restoreState()

        c.saveState()
        c.setFont(self.font_horiz, 8.5)
        c.setFillColorRGB(0.45, 0.45, 0.45)
        c.drawString(self.margin_left, 42.0, f"— {p_num} —")
        c.restoreState()
        _draw_personal_use_watermark(c, self.page_width, self.page_height, self.token_info)

    def _new_page(self) -> None:
        self._flush_page_decorations(self.cur_page)
        self.pdf_canvas.showPage()
        self.cur_page += 1
        self.cur_x = self.page_width - self.margin_right

    def _draw_table_block(self, parsed_table: Any) -> None:
        avail_w = self.cur_x - self.margin_left
        if avail_w < min(240.0, self.page_content_width * 0.65) and self.cur_x < self.page_width - self.margin_right - 1.0:
            self._new_page()
            avail_w = self.page_content_width

        draw_area_w = min(avail_w, self.page_content_width)
        rl_table = _build_reportlab_table(parsed_table, draw_area_w)
        if rl_table is None:
            return

        tw, th = rl_table.wrapOn(self.pdf_canvas, draw_area_w, self.content_height)
        if th <= self.content_height:
            draw_x = max(self.margin_left, self.cur_x - tw)
            rl_table.drawOn(self.pdf_canvas, draw_x, self.page_height - self.margin_top - th)
            self.cur_x = draw_x - self.line_pitch
            return

        if self.cur_x < self.page_width - self.margin_right - 1.0:
            self._new_page()
        rl_full = _build_reportlab_table(parsed_table, self.page_content_width)
        if rl_full is None:
            return
        pending = [rl_full]
        while pending:
            part = pending.pop(0)
            _, p_h = part.wrapOn(self.pdf_canvas, self.page_content_width, self.content_height)
            if p_h <= self.content_height:
                part.drawOn(self.pdf_canvas, self.margin_left, self.page_height - self.margin_top - p_h)
                self.cur_x = self.margin_left - self.line_pitch
                continue
            splits = part.split(self.page_content_width, self.content_height)
            if splits and len(splits) > 1:
                _, s0_h = splits[0].wrapOn(self.pdf_canvas, self.page_content_width, self.content_height)
                splits[0].drawOn(self.pdf_canvas, self.margin_left, self.page_height - self.margin_top - s0_h)
                self._new_page()
                pending = list(splits[1:]) + pending
            else:
                part.drawOn(self.pdf_canvas, self.margin_left, max(self.margin_bottom, self.page_height - self.margin_top - p_h))
                self.cur_x = self.margin_left - self.line_pitch

    def _draw_image_line(self, parsed: Dict[str, Any]) -> None:
        is_eq = bool(parsed.get("is_equation", False))
        avail_w = self.cur_x - self.margin_left
        if avail_w < 120.0 and self.cur_x < self.page_width - self.margin_right - 1.0:
            self._new_page()
            avail_w = self.page_content_width

        loaded = _load_pdf_image_for_draw(
            parsed["img_src"],
            base_dir=self.base_dir,
            max_w=min(avail_w, self.page_content_width * 0.85),
            max_h=self.content_height * (0.25 if is_eq else 0.75),
            is_equation=is_eq,
        )
        c = self.pdf_canvas
        if loaded is not None:
            ir, draw_w, draw_h = loaded
            if self.cur_x - draw_w < self.margin_left and self.cur_x < self.page_width - self.margin_right - 1.0:
                self._new_page()
            draw_x = max(self.margin_left, self.cur_x - draw_w)
            draw_y = self.page_height - self.margin_top - draw_h
            c.saveState()
            c.drawImage(ir, draw_x, draw_y, width=draw_w, height=draw_h, mask="auto")
            c.restoreState()
            self.cur_x = draw_x - self.line_pitch
            return

        if self.cur_x - self.line_pitch < self.margin_left:
            self._new_page()
        fallback = f"［{_to_fullwidth_for_vertical(parsed['alt_text'])}］"
        c.saveState()
        text_obj = c.beginText()
        text_obj.setTextOrigin(self.cur_x, self.page_height - self.margin_top)
        text_obj.setFont(self.font_body, 9.5)
        c.setFillColorRGB(0.45, 0.45, 0.45)
        text_obj.textOut(fallback)
        c.drawText(text_obj)
        c.restoreState()
        self.cur_x -= self.line_pitch

    def _prepare_vertical_text(self, parsed: Dict[str, Any]) -> Tuple[str, int, float]:
        space_before = self.vert_metrics[parsed["kind"]][2]
        if parsed["is_bold_para"]:
            clean_text = _to_fullwidth_for_vertical(parsed["body_txt"])
            full_line_text = "　" + clean_text if not clean_text.startswith("　") else clean_text
            return full_line_text, 0, self.line_pitch * 0.3
        if parsed["has_speaker"]:
            speaker_txt = _to_fullwidth_for_vertical(parsed["speaker_txt"])
            body_txt = _to_fullwidth_for_vertical(parsed["body_txt"])
            return speaker_txt + "　" + body_txt, len(speaker_txt), space_before
        clean_text = _to_fullwidth_for_vertical(parsed["body_txt"])
        if parsed["is_h"]:
            return "　　" + clean_text, 0, space_before
        if parsed["is_list_item"]:
            return "　・" + clean_text, 0, space_before
        if parsed["is_quote_note"]:
            return "　　" + clean_text, 0, space_before
        if not clean_text.startswith(("　", "「", "『", "（")):
            return "　" + clean_text, 0, space_before
        return clean_text, 0, space_before

    def _draw_text_line(self, parsed: Dict[str, Any]) -> None:
        f_size, l_pitch, _, space_after = self.vert_metrics[parsed["kind"]]
        full_line_text, speaker_len, space_before = self._prepare_vertical_text(parsed)
        sub_lines = _break_vertical_lines(full_line_text, max(10, int(self.content_height / f_size)))
        if self.cur_x - (space_before + len(sub_lines) * l_pitch + space_after) < self.margin_left:
            self._new_page()

        is_h = parsed["is_h"]
        if is_h and self.outline_mgr is not None:
            bm_key = f"bm_vert_p{self.cur_page}_{self.h_counter}"
            self.h_counter += 1
            self.outline_mgr.add_heading(parsed["h_text"], parsed["h_level"], bm_key)

        self.cur_x -= space_before
        c = self.pdf_canvas
        for line_idx, sline in enumerate(sub_lines):
            c.saveState()
            text_obj = c.beginText()
            text_obj.setTextOrigin(self.cur_x, self.page_height - self.margin_top)
            if is_h or parsed["is_bold_para"]:
                text_obj.setFont(self.font_bold, f_size)
                c.setFillColorRGB(*(0.08, 0.08, 0.08) if is_h else (0.10, 0.10, 0.10))
                text_obj.textOut(sline)
            elif parsed["is_quote_note"]:
                text_obj.setFont(self.font_body, f_size)
                c.setFillColorRGB(0.35, 0.35, 0.35)
                text_obj.textOut(sline)
            else:
                c.setFillColorRGB(0.12, 0.12, 0.12)
                if line_idx == 0 and parsed["has_speaker"] and len(sline) > speaker_len:
                    text_obj.setFont(self.font_bold, f_size)
                    text_obj.textOut(sline[:speaker_len])
                    text_obj.setFont(self.font_body, f_size)
                    text_obj.textOut(sline[speaker_len:])
                elif line_idx == 0 and parsed["has_speaker"]:
                    text_obj.setFont(self.font_bold, f_size)
                    text_obj.textOut(sline)
                else:
                    text_obj.setFont(self.font_body, f_size)
                    text_obj.textOut(sline)
            c.drawText(text_obj)
            c.restoreState()
            self.cur_x -= l_pitch
        self.cur_x -= space_after

    def render(self, markdown_text: str) -> int:
        lines = markdown_text.splitlines()
        idx = 0
        while idx < len(lines):
            parsed_table, next_idx = parse_any_table_block(lines, idx)
            if parsed_table is not None:
                self._draw_table_block(parsed_table)
                idx = next_idx
                continue

            parsed = _parse_markdown_pdf_line(lines[idx])
            idx += 1
            kind = parsed["kind"]
            if kind == "blank":
                self.cur_x -= self.line_pitch * 0.5
                if self.cur_x < self.margin_left:
                    self._new_page()
            elif kind == "page_break":
                self._new_page()
            elif kind == "image":
                self._draw_image_line(parsed)
            else:
                self._draw_text_line(parsed)

        self._flush_page_decorations(self.cur_page)
        _draw_colophon_footer_notice(self.pdf_canvas, self.page_width, margin_left=self.margin_left)
        self.pdf_canvas.showPage()
        return self.cur_page + 1


def _draw_vertical_markdown(
    pdf_canvas: canvas.Canvas,
    markdown_text: str,
    page_width: float,
    page_height: float,
    start_page_num: int = 1,
    title: str = "",
    outline_mgr: Optional[OutlineManager] = None,
    token_info: Optional[Dict[str, str]] = None,
    base_dir: Optional[str] = None,
) -> int:
    """高品質な縦書き書籍（小説・文芸・対談本）風組版で Markdown をレンダリングする"""
    renderer = _VerticalMarkdownRenderer(
        pdf_canvas, page_width, page_height, start_page_num, title, outline_mgr, token_info, base_dir
    )
    return renderer.render(markdown_text)


def build_markdown_pdf(
    markdown_text: str,
    output_pdf_path: str = "output/rendered.pdf",
    image_dir: Optional[str] = None,
    is_vertical: bool = True,
    include_cover: bool = True,
    title: Optional[str] = None,
    show_qr_stamp: bool = True,
    enable_traceability: bool = True,
    enable_pdf_protection: bool = True,
    custom_label: str = "",
    on_progress: Optional[Callable[[int, int, str], None]] = None,
) -> str:
    """
    Markdown テキストを標準 A4 用紙にレンダリング組版した高品質 PDF を生成する。

    :param markdown_text: 抽出・整形された Markdown テキスト
    :param output_pdf_path: 出力先 PDF パス
    :param image_dir: キャプチャ元画像ディレクトリ（表紙用）
    :param is_vertical: 縦書き (True) / 横書き (False)
    :param include_cover: 先頭画像を表紙として配置するかどうか
    :param title: ドキュメントタイトル（未指定時は Markdown から自動抽出）
    :param show_qr_stamp: 可視QRコードスタンプをページ余白に描画するか（OFF時でも不可視署名はメタデータに埋め込まれます）
    :param enable_traceability: トレーサビリティ機能フラグ
    :param enable_pdf_protection: PDF編集・改変禁止ロック（Owner Password暗号化）
    :param custom_label: ユーザー指定の任意ラベル（最大32文字）
    :param on_progress: 進捗通知コールバック (現在ステップ, 総ステップ数, メッセージ)
    :return: 生成された PDF の絶対パス
    """
    _ensure_cid_fonts_registered()

    token_info = (
        generate_traceability_token(custom_label=custom_label)
        if enable_traceability
        else None
    )
    token_info_for_stamp = token_info if (token_info and show_qr_stamp) else None

    out_path = Path(output_pdf_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if not title:
        title = extract_title_from_markdown(markdown_text, default_title=out_path.stem)

    page_w, page_h = A4  # 595.275 x 841.890 pt

    if on_progress:
        on_progress(1, 4, "組版レイアウトを初期化中...")

    pdf_canvas = canvas.Canvas(str(out_path), pagesize=A4)
    apply_pdf_metadata(pdf_canvas, title, token_info)

    # PDF リーダーで目次（しおりツリー）を標準展開
    pdf_canvas.showOutline()
    outline_mgr = OutlineManager(pdf_canvas)

    cur_page_num = 1

    # 1. 表紙ページの生成
    cover_image_path = None
    if include_cover and image_dir and os.path.isdir(image_dir):
        imgs = collect_image_files(image_dir)
        if imgs:
            cover_image_path = imgs[0]

    if cover_image_path and os.path.isfile(cover_image_path):
        if on_progress:
            on_progress(2, 4, "表紙ページを描画中...")

        try:
            outline_mgr.add_heading("表紙", 0, "cover_page")
            with Image.open(cover_image_path) as c_img:
                im_w, im_h = c_img.size

                # A4 内に美しく収まるサイズを計算
                max_w = page_w - 130.0
                max_h = page_h - 200.0
                scale = min(max_w / im_w, max_h / im_h)
                draw_w = im_w * scale
                draw_h = im_h * scale
                draw_x = (page_w - draw_w) * 0.5
                draw_y = (page_h - draw_h) * 0.5 + 25.0

                buf = image_to_jpeg_bytes(c_img, quality=92)
                ir = ImageReader(buf)

                # 表紙画像に薄い外枠シャドウを施して書籍感を強調
                pdf_canvas.saveState()
                pdf_canvas.setStrokeColorRGB(0.85, 0.85, 0.85)
                pdf_canvas.setLineWidth(0.8)
                pdf_canvas.rect(draw_x - 1, draw_y - 1, draw_w + 2, draw_h + 2)
                pdf_canvas.drawImage(ir, draw_x, draw_y, width=draw_w, height=draw_h)
                pdf_canvas.restoreState()

            # 書籍タイトルの表示（下部に端正にセンタリング）
            pdf_canvas.saveState()
            pdf_canvas.setFont("HeiseiKakuGo-W5", 13.0)
            pdf_canvas.setFillColorRGB(0.15, 0.15, 0.15)
            t_w = pdfmetrics.stringWidth(title, "HeiseiKakuGo-W5", 13.0)
            pdf_canvas.drawString((page_w - t_w) * 0.5, 48.0, title)

            # 表紙下部の控えめな私的利用限定注意書き
            cover_notice = "Personal Use Only — 私的使用のための複製限定（第三者への譲渡・共有・再配布禁止）"
            pdf_canvas.setFont("HeiseiMin-W3", 7.2)
            if hasattr(pdf_canvas, "setFillAlpha"):
                pdf_canvas.setFillAlpha(0.45)
            pdf_canvas.setFillColorRGB(0.45, 0.45, 0.45)
            cn_w = pdfmetrics.stringWidth(cover_notice, "HeiseiMin-W3", 7.2)
            pdf_canvas.drawString((page_w - cn_w) * 0.5, 30.0, cover_notice)
            pdf_canvas.restoreState()

            # 表紙右下隅のトレーサビリティスタンプまたはウォーターマーク
            _draw_personal_use_watermark(pdf_canvas, page_w, page_h, token_info_for_stamp)

            pdf_canvas.showPage()
            cur_page_num = 1
        except Exception as e:
            logger.warning("表紙描画エラー (%s): %s", cover_image_path, e, exc_info=True)

    # 2. 本文ページのレンダリング
    if on_progress:
        mode_str = "縦書き書籍風" if is_vertical else "横書き資料風"
        on_progress(3, 4, f"本文を高品質組版レンダリング中 ({mode_str})...")

    render_base_dir = image_dir if image_dir and os.path.isdir(image_dir) else str(out_path.parent)

    if is_vertical:
        _draw_vertical_markdown(
            pdf_canvas=pdf_canvas,
            markdown_text=markdown_text,
            page_width=page_w,
            page_height=page_h,
            start_page_num=cur_page_num,
            title=title,
            outline_mgr=outline_mgr,
            token_info=token_info_for_stamp,
            base_dir=render_base_dir,
        )
    else:
        _draw_horizontal_markdown(
            pdf_canvas=pdf_canvas,
            markdown_text=markdown_text,
            page_width=page_w,
            page_height=page_h,
            start_page_num=cur_page_num,
            title=title,
            outline_mgr=outline_mgr,
            token_info=token_info_for_stamp,
            base_dir=render_base_dir,
        )

    # 3. PDF 保存
    pdf_canvas.save()

    # 4. 改ざん・QR削除防止のための権限パスワードロック（暗号化）
    if enable_pdf_protection:
        try:
            apply_pdf_protection(str(out_path))
        except Exception as e:
            logger.warning("組版PDF暗号化保護の適用中にエラーが発生しました: %s", e, exc_info=True)

    if on_progress:
        on_progress(4, 4, "組版PDFの生成が完了しました。")

    return str(out_path)
