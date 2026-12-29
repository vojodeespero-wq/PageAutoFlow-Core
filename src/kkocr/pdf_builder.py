"""
PageAutoFlow - サーチャブルPDF（画像＋透明テキスト結合）ビルダー

キャプチャ画像と ndlocr-lite による OCR 結果（XML）を結合し、
見た目は元画像のまま、裏側に正確な座標で透明テキストが配置された
サーチャブルPDF（テキスト選択・コピー・全文検索可能）を生成するモジュール。
"""
import os
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import Image
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from kkocr.constants import DIR_TEMP_CAPTURES, DIR_TEMP_OUT
from kkocr.logger import get_logger
from kkocr.output_common import (
    apply_pdf_metadata,
    collect_image_files,
    draw_personal_use_watermark_box,
    ensure_cid_fonts_registered,
    extract_page_titles_from_markdown,
    extract_title_from_xml,
    find_matching_xml,
    image_to_jpeg_bytes,
)
from kkocr.pdf_outline import (
    NombreCandidate,
    OutlineItem,
    apply_pdf_page_labels,
    extract_document_outline,
    extract_page_nombre_candidates,
    infer_page_labels,
)
from kkocr.security import (
    apply_pdf_protection,
    draw_pdf_traceability_stamp,
    generate_traceability_token,
)

logger = get_logger("kkocr.pdf_builder")


def _ensure_cid_fonts_registered() -> None:
    """ReportLab 用の日本語 CID フォント（横書き用・縦書き専用）を登録する"""
    ensure_cid_fonts_registered(include_vertical_variants=True)


def _draw_personal_use_watermark(
    canvas_obj: canvas.Canvas, page_w: float, page_h: float
) -> None:
    """ページ右下隅に「Personal Use Only」ウォーターマークを描画する。"""
    draw_personal_use_watermark_box(
        canvas_obj=canvas_obj,
        page_w=page_w,
        margin_r=max(8.0, page_w * 0.012),
        margin_b=max(6.0, page_h * 0.008),
        font_size=max(8.5, min(page_w, page_h) * 0.012),
    )


def _draw_line_text(
    canvas_obj: canvas.Canvas,
    text: str,
    x: float,
    y: float,
    width: float,
    height: float,
    img_height: float,
    visible: bool = False,
) -> None:
    """
    1行分のテキストを、OCR bbox に合わせて適切なフォント・座標・スケールで描画する。
    visible=False の場合は Text Rendering Mode 3（透明テキスト）を使用。
    """
    if not text:
        return

    is_vertical = height > (width * 1.1)

    if is_vertical:
        font_name = "HeiseiMin-W3-V"
        cross_size = width
    else:
        font_name = "HeiseiKakuGo-W5"
        cross_size = height

    fontsize = max(1.0, cross_size * 0.95)

    # 画像座標系（上原点）から PDF 座標系（下原点）への変換
    y_top = img_height - y

    canvas_obj.saveState()
    try:
        if visible:
            canvas_obj.setFillColorRGB(0.0, 0.2, 0.8)

        text_obj = canvas_obj.beginText()
        text_obj.setFont(font_name, fontsize)
        # 3 = テキスト不可視（透明テキスト）、0 = 通常描画
        text_obj.setTextRenderMode(0 if visible else 3)

        if is_vertical:
            # 縦書き: 縦書きCIDフォントはテキスト原点のXが文字中央付近となるため bbox 中央に配置
            draw_x = x + width * 0.5
            draw_y = y_top
            text_obj.setTextOrigin(draw_x, draw_y)

            text_len = len(text)
            if text_len > 1:
                target_pitch = height / text_len
                # vertical writing mode では charSpace がピッチ調整に作用
                vertical_char_space = fontsize - target_pitch
                text_obj.setCharSpace(vertical_char_space)

            text_obj.textOut(text)
        else:
            # 横書き: ベースラインを行中央〜下部に合わせる
            draw_x = x
            draw_y = y_top - height + max((height - fontsize) * 0.5, 0.0)
            text_obj.setTextOrigin(draw_x, draw_y)

            natural_width = pdfmetrics.stringWidth(text, font_name, fontsize)
            if natural_width > 1e-6:
                # 行幅に合わせて横倍率を自動伸縮
                horiz_scale = 100.0 * width / natural_width
                text_obj.setHorizScale(horiz_scale)

            text_obj.textOut(text)

        canvas_obj.drawText(text_obj)
    finally:
        canvas_obj.restoreState()


# 共通処理は output_common へ集約
_extract_page_titles_from_markdown = extract_page_titles_from_markdown
_extract_title_from_xml = extract_title_from_xml
_find_matching_xml = find_matching_xml


def _build_ocr_filter_context(
    image_files: List[str], ocr_dir: str
) -> Tuple[Any, Dict[str, Any]]:
    """ゴミ文字・柱・ノンブル除外用の文書全体コンテキストと判定関数群を構築する。"""
    doc_ctx = None
    filter_fns: Dict[str, Any] = {
        "extract_page_layout_blocks": None,
        "filter_equation_blocks": None,
        "is_suppressed_by_equation": None,
        "is_excluded": None,
        "is_garbage": None,
        "is_likely_toc": None,
    }
    try:
        from kkocr.markdown_builder import build_document_context
        from kkocr.md_layout_utils import (
            extract_page_layout_blocks,
            filter_equation_blocks_and_suppressed_lines,
            is_excluded_page_line,
            is_line_suppressed_by_equation_for_pdf,
            is_ocr_garbage_line,
            is_raw_page_likely_toc,
        )

        filter_fns["extract_page_layout_blocks"] = extract_page_layout_blocks
        filter_fns["filter_equation_blocks"] = filter_equation_blocks_and_suppressed_lines
        filter_fns["is_suppressed_by_equation"] = is_line_suppressed_by_equation_for_pdf
        filter_fns["is_excluded"] = is_excluded_page_line
        filter_fns["is_garbage"] = is_ocr_garbage_line
        filter_fns["is_likely_toc"] = is_raw_page_likely_toc

        xml_candidates = [
            xp for xp in (_find_matching_xml(p, ocr_dir) for p in image_files) if xp and os.path.isfile(xp)
        ]
        if xml_candidates:
            doc_ctx = build_document_context(xml_candidates, None)
    except Exception:
        doc_ctx = None
        for k in filter_fns:
            filter_fns[k] = None
    return doc_ctx, filter_fns


def _draw_page_ocr_text_layer(
    pdf_canvas: canvas.Canvas,
    xml_path: str,
    page_idx: int,
    img_w: int,
    img_h: int,
    visible_text: bool,
    doc_ctx: Any,
    filter_fns: Dict[str, Any],
) -> None:
    """1ページ分の OCR XML を解析し、除外判定を通過した行を透明テキスト層として描画する。"""
    extract_page_blocks = filter_fns.get("extract_page_layout_blocks")
    filter_equation_blocks = filter_fns.get("filter_equation_blocks")
    is_suppressed_by_equation = filter_fns.get("is_suppressed_by_equation")
    is_excluded = filter_fns.get("is_excluded")
    is_garbage = filter_fns.get("is_garbage")
    is_likely_toc = filter_fns.get("is_likely_toc")

    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()
        page_elem = root.find(".//PAGE")
        if page_elem is None:
            page_elem = root

        try:
            page_w = int(float(page_elem.get("WIDTH", img_w)))
        except (TypeError, ValueError):
            page_w = int(img_w)
        try:
            page_h = int(float(page_elem.get("HEIGHT", img_h)))
        except (TypeError, ValueError):
            page_h = int(img_h)

        is_toc_candidate = False
        strict_exclusion_rects: List[Tuple[float, float, float, float]] = []
        header_exclusion_rects: List[Tuple[float, float, float, float]] = []
        line_to_tb: Dict[int, int] = {}
        valid_equation_blocks: List[Any] = []
        if extract_page_blocks is not None and is_likely_toc is not None:
            is_toc_candidate = (
                (doc_ctx is not None and page_idx in doc_ctx.toc_pages)
                or is_likely_toc(page_elem)
            )
            layout_blocks = extract_page_blocks(
                page_elem, is_toc_candidate=is_toc_candidate
            )
            strict_exclusion_rects = layout_blocks.strict_exclusion_rects
            header_exclusion_rects = layout_blocks.header_exclusion_rects
            line_to_tb = layout_blocks.line_to_tb
            if filter_equation_blocks is not None and layout_blocks.equation_blocks:
                valid_equation_blocks, _ = filter_equation_blocks(
                    page_elem, layout_blocks.equation_blocks, page_w, page_h
                )

        lines: List[Tuple[int, ET.Element]] = []
        for line_elem in root.findall(".//LINE"):
            try:
                order = int(line_elem.get("ORDER", "0"))
            except ValueError:
                order = 0
            lines.append((order, line_elem))
        lines.sort(key=lambda item: item[0])

        for _, line_elem in lines:
            if line_to_tb.get(id(line_elem), -1) == -999:
                continue

            text = line_elem.get("STRING", "").strip()
            if not text:
                continue

            l_type = (line_elem.get("TYPE") or "本文").strip()
            try:
                conf = float(line_elem.get("CONF", 1.0))
            except (TypeError, ValueError):
                conf = 1.0

            if conf < 0.25 and l_type != "タイトル本文":
                continue

            try:
                lx = float(line_elem.get("X", 0))
                ly = float(line_elem.get("Y", 0))
                lw = float(line_elem.get("WIDTH", 0))
                lh = float(line_elem.get("HEIGHT", 0))
            except ValueError:
                continue

            if lw <= 0 or lh <= 0:
                continue

            is_line_vertical = lh > (lw * 1.1)
            if is_garbage is not None and is_garbage(
                text, conf, int(lx), int(ly), int(lw), int(lh), page_w, page_h, is_line_vertical
            ):
                continue

            if is_excluded is not None and is_excluded(
                text, l_type, int(lx), int(ly), int(lw), int(lh),
                page_w, page_h, is_toc_candidate, strict_exclusion_rects, header_exclusion_rects, doc_ctx,
            ):
                continue

            # 数式ブロック上の低信頼度（文字化け）行のみ透明テキスト層から抑止（高信頼単純式は検索性維持）
            if (
                is_suppressed_by_equation is not None
                and valid_equation_blocks
                and is_suppressed_by_equation(lx, ly, lw, lh, conf, valid_equation_blocks)
            ):
                continue

            _draw_line_text(
                canvas_obj=pdf_canvas,
                text=text,
                x=lx,
                y=ly,
                width=lw,
                height=lh,
                img_height=img_h,
                visible=visible_text,
            )
    except Exception as e:
        logger.warning("XML読み込み・テキスト配置エラー (%s): %s", xml_path, e, exc_info=True)


def _register_page_outlines(
    pdf_canvas: canvas.Canvas,
    page_idx: int,
    page_items: List[OutlineItem],
    prev_outline_level: int,
) -> int:
    """1ページ分の PDF アウトライン（しおり）を登録し、更新後の階層レベルを返す。"""
    for item_idx, item in enumerate(page_items):
        bm_key = f"outline_{page_idx}_{item_idx}"
        if item.top is not None:
            pdf_canvas.bookmarkPage(
                bm_key,
                fit="XYZ",
                left=item.left if item.left is not None else 0.0,
                top=item.top,
            )
        else:
            pdf_canvas.bookmarkPage(bm_key)
        safe_level = min(item.level, prev_outline_level + 1)
        pdf_canvas.addOutlineEntry(item.title, bm_key, level=safe_level, closed=False)
        prev_outline_level = safe_level
    return prev_outline_level


def _apply_page_watermark_and_token(
    pdf_canvas: canvas.Canvas,
    img_w: int,
    img_h: int,
    show_qr_stamp: bool,
    token_info: Optional[Dict[str, str]],
    page_idx: int = 1,
) -> None:
    """ページ右下隅の可視QR/透かしスタンプおよび不可視電子透かしテキスト（1頁目のみ）を描画する。"""
    if show_qr_stamp and token_info:
        draw_pdf_traceability_stamp(pdf_canvas, img_w, img_h, token_info)
    else:
        _draw_personal_use_watermark(pdf_canvas, img_w, img_h)

    # 透明テキスト層への [PAF-v2] トークン埋め込みは1頁目のみ行う
    if token_info and page_idx == 1:
        _draw_line_text(
            canvas_obj=pdf_canvas,
            text=token_info["payload"].replace("\n", " "),
            x=10.0,
            y=10.0,
            width=100.0,
            height=6.0,
            img_height=img_h,
            visible=False,
        )


def _finalize_searchable_pdf_postprocess(
    output_pdf_path: str,
    nombre_candidates_by_page: Dict[int, List[NombreCandidate]],
    total_pages: int,
    enable_pdf_protection: bool,
) -> None:
    """保存済み PDF に対して論理ページ番号 (/PageLabels) と暗号化保護を適用する。"""
    try:
        page_label_ranges = infer_page_labels(nombre_candidates_by_page, total_pages)
        if page_label_ranges:
            apply_pdf_page_labels(output_pdf_path, page_label_ranges)
    except Exception as e:
        logger.warning("PDF論理ページ番号（PageLabels）の付与中にエラーが発生しました: %s", e, exc_info=True)

    if enable_pdf_protection:
        try:
            apply_pdf_protection(output_pdf_path)
        except Exception as e:
            logger.warning("PDF暗号化保護の適用中にエラーが発生しました: %s", e, exc_info=True)


def build_searchable_pdf(
    image_dir: str = DIR_TEMP_CAPTURES,
    ocr_dir: str = DIR_TEMP_OUT,
    output_pdf_path: str = "output/searchable.pdf",
    markdown_text: str = "",
    title: Optional[str] = None,
    image_quality: int = 92,
    visible_text: bool = False,
    show_qr_stamp: bool = True,
    enable_traceability: bool = True,
    enable_pdf_protection: bool = True,
    custom_label: str = "",
    on_progress: Optional[Callable[[int, int, str], None]] = None,
) -> str:
    """
    指定ディレクトリ内の画像と OCR XML を合成し、目次データ（しおり）付きサーチャブルPDFを生成する。
    """
    _ensure_cid_fonts_registered()
    image_quality = max(1, min(100, int(image_quality)))

    token_info = (
        generate_traceability_token(custom_label=custom_label)
        if enable_traceability
        else None
    )

    image_files = collect_image_files(image_dir)
    if not image_files:
        raise FileNotFoundError(f"キャプチャ画像が見つかりません: {image_dir}")

    total_pages = len(image_files)
    Path(output_pdf_path).parent.mkdir(parents=True, exist_ok=True)

    with Image.open(image_files[0]) as first_img:
        init_w, init_h = first_img.size

    pdf_canvas = canvas.Canvas(output_pdf_path, pagesize=(init_w, init_h))
    doc_title = title if title else Path(output_pdf_path).stem
    apply_pdf_metadata(pdf_canvas, doc_title, token_info)
    pdf_canvas.showOutline()

    has_ocr_dir = bool(ocr_dir and os.path.isdir(ocr_dir))
    outline_items = (
        extract_document_outline(
            image_files=image_files,
            ocr_dir=ocr_dir,
            markdown_text=markdown_text,
        )
        if has_ocr_dir
        else []
    )
    outline_by_page: Dict[int, List[OutlineItem]] = {}
    for item in outline_items:
        outline_by_page.setdefault(item.page_idx, []).append(item)

    doc_ctx, filter_fns = (
        _build_ocr_filter_context(image_files, ocr_dir)
        if has_ocr_dir
        else (None, {})
    )
    prev_outline_level = -1
    nombre_candidates_by_page: Dict[int, List[NombreCandidate]] = {}
    pdf_kind_label = "サーチャブルPDF" if has_ocr_dir else "画像PDF"

    for idx, img_path in enumerate(image_files, 1):
        if on_progress:
            on_progress(idx, total_pages, f"{pdf_kind_label}生成中: {idx}/{total_pages} ページ")

        with Image.open(img_path) as pil_img:
            img_w, img_h = pil_img.size
            pdf_canvas.setPageSize((img_w, img_h))
            ir = ImageReader(image_to_jpeg_bytes(pil_img, quality=image_quality)) if image_quality < 100 else ImageReader(img_path)
            pdf_canvas.drawImage(ir, 0, 0, width=img_w, height=img_h)

        xml_path = _find_matching_xml(img_path, ocr_dir) if has_ocr_dir else None
        if xml_path and os.path.isfile(xml_path):
            nombre_cands = extract_page_nombre_candidates(
                xml_path=xml_path,
                img_w=float(img_w),
                img_h=float(img_h),
                page_idx=idx,
            )
            if nombre_cands:
                nombre_candidates_by_page[idx] = nombre_cands
            _draw_page_ocr_text_layer(
                pdf_canvas=pdf_canvas,
                xml_path=xml_path,
                page_idx=idx,
                img_w=img_w,
                img_h=img_h,
                visible_text=visible_text,
                doc_ctx=doc_ctx,
                filter_fns=filter_fns,
            )

        prev_outline_level = _register_page_outlines(
            pdf_canvas, idx, outline_by_page.get(idx, []), prev_outline_level
        )
        _apply_page_watermark_and_token(
            pdf_canvas, img_w, img_h, show_qr_stamp, token_info, page_idx=idx
        )
        pdf_canvas.showPage()

    pdf_canvas.save()
    _finalize_searchable_pdf_postprocess(
        output_pdf_path, nombre_candidates_by_page, total_pages, enable_pdf_protection
    )

    if on_progress:
        on_progress(total_pages, total_pages, f"{pdf_kind_label}の生成が完了しました。")

    return str(Path(output_pdf_path).resolve())
