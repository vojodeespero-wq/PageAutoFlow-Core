"""
PageAutoFlow - PDF解析およびレンダリング（画像化）モジュール
- pypdf を用いたPDFテキスト・画像・サーチャブル状態の判定
- pypdfium2 を用いた高品質PDFページラスタライズ（画像化）
"""
from dataclasses import dataclass, field
import os
from typing import Callable, List, Optional

from PIL import Image
import pypdf
import pypdfium2

from kkocr.i18n import t
from kkocr.logger import get_logger

logger = get_logger("kkocr.pdf_inspector")


@dataclass
class PDFAnalysisResult:
    """PDF解析結果データクラス"""
    pdf_path: str
    total_pages: int = 0
    pages_with_text: int = 0
    total_char_count: int = 0
    has_images: bool = False
    pdf_type: str = "NONE"  # "SEARCHABLE" | "VECTOR_TEXT" | "NONE"
    type_label: str = "OCRデータなし (画像のみ)"
    is_searchable: bool = False
    page_texts: List[str] = field(default_factory=list)
    summary_markdown: str = ""


def inspect_pdf(pdf_path: str) -> PDFAnalysisResult:
    """
    指定されたPDFファイルを解析し、テキストの有無・画像オブジェクトの有無から
    サーチャブルPDFか否かを判定して詳細サマリーと抽出テキストを返す。

    :param pdf_path: 解析対象のPDFファイルパス
    :return: PDFAnalysisResult
    """
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError(t("pdfinsp.not_found", path=pdf_path))

    filename = os.path.basename(pdf_path)
    logger.info(f"PDF解析開始: {pdf_path}")

    reader = pypdf.PdfReader(pdf_path)
    total_pages = len(reader.pages)
    page_texts: List[str] = []
    pages_with_text = 0
    total_chars = 0
    has_images_any = False

    for idx, page in enumerate(reader.pages, 1):
        # 1. テキスト抽出
        try:
            txt = page.extract_text() or ""
        except Exception as e:
            logger.warning(f"ページ {idx} のテキスト抽出でエラー: {e}")
            txt = ""

        page_texts.append(txt)
        clean_txt = "".join(txt.split())
        c_len = len(clean_txt)
        if c_len > 0:
            pages_with_text += 1
            total_chars += c_len

        # 2. 画像オブジェクトの検出
        if not has_images_any:
            try:
                if len(page.images) > 0:
                    has_images_any = True
                else:
                    # XObject 内の画像オブジェクトを詳細走査
                    resources = page.get("/Resources", {})
                    if hasattr(resources, "get_object"):
                        resources = resources.get_object()
                    x_objects = resources.get("/XObject", {})
                    if hasattr(x_objects, "get_object"):
                        x_objects = x_objects.get_object()
                    for obj_name in x_objects:
                        obj = x_objects[obj_name]
                        if hasattr(obj, "get_object"):
                            obj = obj.get_object()
                        if obj.get("/Subtype") == "/Image":
                            has_images_any = True
                            break
            except Exception as e:
                logger.debug(f"ページ {idx} の画像検出判定で例外（無視可能）: {e}")

    # 3. 判定ロジック
    # 空白以外の文字が一定量以上あればテキストありと判定
    has_text = total_chars >= 5 or (pages_with_text > 0 and total_chars > 0)

    if has_text and has_images_any:
        pdf_type = "SEARCHABLE"
        type_label = t("pdfinsp.searchable")
        is_searchable = True
    elif has_text and not has_images_any:
        pdf_type = "VECTOR_TEXT"
        type_label = t("pdfinsp.electronic")
        is_searchable = True
    else:
        pdf_type = "NONE"
        type_label = t("pdfinsp.image_only")
        is_searchable = False

    # 4. サマリー Markdown の生成
    searchable_label = t("pdfinsp.compat_ok") if is_searchable else t("pdfinsp.compat_ng")

    md_lines = [
        t(
            "pdfinsp.report",
            name=filename,
            kind=type_label,
            total=total_pages,
            text_pages=f"{pages_with_text} / {total_pages}",
            chars=f"{total_chars:,}",
            compat=searchable_label,
        ).rstrip("\n"),
        "",
        "---",
        "",
        t("pdfinsp.detected_heading"),
    ]

    if has_text:
        for p_idx, p_txt in enumerate(page_texts, 1):
            p_strip = p_txt.strip()
            md_lines.append(f"{t('pdfinsp.page_heading', p=p_idx)}\n")
            if p_strip:
                md_lines.append(p_strip)
            else:
                md_lines.append(t("pdfinsp.no_text_page"))
    else:
        md_lines.append(t("pdfinsp.no_text_all"))

    summary_md = "\n".join(md_lines)

    result = PDFAnalysisResult(
        pdf_path=pdf_path,
        total_pages=total_pages,
        pages_with_text=pages_with_text,
        total_char_count=total_chars,
        has_images=has_images_any,
        pdf_type=pdf_type,
        type_label=type_label,
        is_searchable=is_searchable,
        page_texts=page_texts,
        summary_markdown=summary_md,
    )
    logger.info(f"PDF解析完了: {filename} -> {type_label} (文字数: {total_chars})")
    return result


def render_pdf_to_images(
    pdf_path: str,
    output_dir: str,
    dpi: int = 300,
    max_pages: Optional[int] = None,
    start_page: int = 1,
    on_progress: Optional[Callable[[int, int, str, Optional[Image.Image]], None]] = None,
    stop_checker: Optional[Callable[[], bool]] = None,
) -> List[str]:
    """
    pypdfium2 を使用してPDFのページを高解像度PNG画像としてレンダリング保存する。

    :param pdf_path: 入力PDFファイルパス
    :param output_dir: 画像保存先ディレクトリ
    :param dpi: レンダリングDPI（デフォルト300DPI）
    :param max_pages: 終了ページ上限 (Noneまたは0の場合は最終ページまで)
    :param start_page: 開始ページ番号（1始まり・シームレス再開時に31などを指定）
    :param on_progress: 進捗通知コールバック (現在ページ, 総ページ数, メッセージ, PILサムネイル)
    :param stop_checker: 中断判定コールバック
    :return: 生成された画像ファイルパスのリスト
    """
    if not os.path.isfile(pdf_path):
        raise FileNotFoundError(t("pdfinsp.not_found", path=pdf_path))

    os.makedirs(output_dir, exist_ok=True)
    scale = dpi / 72.0
    saved_paths: List[str] = []

    logger.info(f"PDF画像レンダリング開始: {pdf_path} (DPI={dpi}, start_page={start_page}) -> {output_dir}")
    doc = pypdfium2.PdfDocument(pdf_path)
    try:
        doc_pages = len(doc)
        start_idx = max(0, int(start_page or 1) - 1)
        end_idx = min(doc_pages, max_pages) if (max_pages and max_pages > 0) else doc_pages
        total_pages = end_idx

        for i in range(start_idx, end_idx):
            if stop_checker and stop_checker():
                logger.info(f"PDFレンダリングがユーザーにより中断されました (処理済: {i}/{total_pages})")
                break

            cur_page = i + 1
            page = doc[i]
            # レンダリング実行
            pil_img = page.render(scale=scale).to_pil()
            out_filename = f"page_{cur_page:04d}.png"
            out_path = os.path.join(output_dir, out_filename)
            pil_img.save(out_path, format="PNG")
            saved_paths.append(out_path)

            msg = t("pdfinsp.rendering_page", cur=cur_page, tot=total_pages)
            logger.debug(msg)
            if on_progress:
                on_progress(cur_page, total_pages, msg, pil_img)

        logger.info(f"PDF画像レンダリング完了: 全 {len(saved_paths)} / {total_pages} ページ")
        return saved_paths
    finally:
        try:
            doc.close()
        except Exception as e:
            logger.debug("PDFクローズ時警告: %s", e)
