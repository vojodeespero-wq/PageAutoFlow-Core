"""
PageAutoFlow 出力ビルダー共通ヘルパーモジュール

PDF / 組版PDF / EPUB ビルダー間で共有される画像収集・変換、XML探索、
見出し抽出、CIDフォント登録、透かし・メタデータ付与を提供する。
"""
import glob
import io
import os
import re
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from PIL import Image
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont

from kkocr.constants import PAF_METADATA_CREATOR

IMAGE_EXTENSIONS: Tuple[str, ...] = ("*.png", "*.jpg", "*.jpeg", "*.webp")

_CID_FONTS_REGISTERED = False
_VERTICAL_CID_FONTS_REGISTERED = False


class VerticalUnicodeCIDFont(UnicodeCIDFont):
    """縦書き専用の CID フォント（横書きフォント名との重複を防ぐための派生クラス）"""

    def __init__(self, face: str, name: str):
        super().__init__(face, isVertical=True)
        self.name = self.fontName = name


def ensure_cid_fonts_registered(include_vertical_variants: bool = False) -> None:
    """
    ReportLab 用の日本語 CID フォントを一括登録する。
    呼び出し順に依存して横書き・縦書き登録が上書きされないよう、
    初回に横書き用（HeiseiKakuGo-W5 / HeiseiMin-W3）と
    縦書き専用（HeiseiKakuGo-W5-V / HeiseiMin-W3-V）をすべて登録する。
    include_vertical_variants 引数は後方互換のために維持している。
    """
    global _CID_FONTS_REGISTERED, _VERTICAL_CID_FONTS_REGISTERED
    _ = include_vertical_variants
    if not _CID_FONTS_REGISTERED or not _VERTICAL_CID_FONTS_REGISTERED:
        pdfmetrics.registerFont(UnicodeCIDFont("HeiseiKakuGo-W5", isVertical=False))
        pdfmetrics.registerFont(UnicodeCIDFont("HeiseiMin-W3", isVertical=False))
        pdfmetrics.registerFont(
            VerticalUnicodeCIDFont("HeiseiKakuGo-W5", "HeiseiKakuGo-W5-V")
        )
        pdfmetrics.registerFont(
            VerticalUnicodeCIDFont("HeiseiMin-W3", "HeiseiMin-W3-V")
        )
        _CID_FONTS_REGISTERED = True
        _VERTICAL_CID_FONTS_REGISTERED = True


def collect_image_files(image_dir: str) -> List[str]:
    """指定ディレクトリ内の対象拡張子画像をソート済みパス一覧で返す。"""
    if not image_dir or not os.path.isdir(image_dir):
        return []
    files: List[str] = []
    for ext in IMAGE_EXTENSIONS:
        files.extend(glob.glob(os.path.join(image_dir, ext)))
    return sorted(set(files))


def find_matching_image(stem: str, image_dir: str) -> Optional[Path]:
    """stem に一致する画像ファイルを対応拡張子（.png/.jpg/.jpeg/.webp）から探索する。"""
    if not image_dir:
        return None
    base_dir = Path(image_dir)
    for ext in (".png", ".jpg", ".jpeg", ".webp", ".PNG", ".JPG", ".JPEG", ".WEBP"):
        candidate = base_dir / f"{stem}{ext}"
        if candidate.is_file():
            return candidate
    return None


def find_matching_xml(img_path: str, ocr_dir: str) -> Optional[str]:
    """画像パスに対応する OCR XML ファイルを探索する。"""
    if not ocr_dir:
        return None
    stem = Path(img_path).stem
    candidate = os.path.join(ocr_dir, f"{stem}.xml")
    if os.path.isfile(candidate):
        return candidate

    img_name = os.path.basename(img_path)
    for xml_file in glob.glob(os.path.join(ocr_dir, "*.xml")):
        try:
            tree = ET.parse(xml_file)
            page_elem = tree.getroot().find("PAGE")
            if page_elem is not None and page_elem.get("IMAGENAME") == img_name:
                return xml_file
        except Exception:
            continue

    return None


def image_to_jpeg_bytes(im: Image.Image, quality: int = 85) -> io.BytesIO:
    """画像を白背景合成・RGB変換のうえ JPEG バイトストリームへ変換する。"""
    q = max(1, min(100, int(quality)))
    buf = io.BytesIO()
    if im.mode in ("RGBA", "LA", "P"):
        bg = Image.new("RGB", im.size, (255, 255, 255))
        alpha = im.convert("RGBA").split()[-1]
        bg.paste(im, mask=alpha)
        bg.save(buf, format="JPEG", quality=q)
    else:
        rgb = im if im.mode == "RGB" else im.convert("RGB")
        rgb.save(buf, format="JPEG", quality=q)
    buf.seek(0)
    return buf


def extract_title_from_markdown(
    markdown_text: str, default_title: str = "電子書籍"
) -> str:
    """Markdown 内の最初の大見出し (# ...) をタイトルとして抽出する。"""
    for line in markdown_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("# ") and not stripped.startswith("## "):
            candidate = stripped.lstrip("#").strip()
            if candidate:
                return candidate
    return default_title


def extract_page_titles_from_markdown(
    markdown_text: str, total_pages: int
) -> Dict[int, str]:
    """
    Markdown テキスト内のページ区切り (--- Nページ ---) や見出しから
    各ページ番号ごとのタイトル候補を抽出する。
    """
    page_titles: Dict[int, str] = {}
    current_page = 1
    page_chunks: Dict[int, List[str]] = {i: [] for i in range(1, total_pages + 1)}

    for line in markdown_text.splitlines():
        line_s = line.strip()
        m_page = re.search(r"---.*?(\d+).*?ページ.*?---", line_s)
        if not m_page:
            m_page = re.search(r"---.*?ページ.*?(\d+).*?---", line_s)
        if m_page:
            try:
                p_num = int(m_page.group(1))
                if 1 <= p_num <= total_pages:
                    current_page = p_num
            except ValueError:
                pass
            continue
        if 1 <= current_page <= total_pages:
            page_chunks[current_page].append(line_s)

    for p_num, lines in page_chunks.items():
        found_title: Optional[str] = None
        for ln in lines:
            if ln.startswith("# ") and not ln.startswith("## "):
                found_title = ln.lstrip("#").strip()
                break
            if ln.startswith("## ") and not found_title:
                found_title = ln.lstrip("#").strip()
            elif ln.startswith("### ") and not found_title:
                found_title = ln.lstrip("#").strip()

        if not found_title:
            for ln in lines:
                clean = re.sub(r"[*＊#`_]", "", ln).strip()
                if clean and len(clean) >= 2 and not clean.startswith("---"):
                    m_spk = re.match(r"^[【\[](.*?)[】\]]", clean)
                    if m_spk:
                        found_title = m_spk.group(1)
                    else:
                        found_title = clean[:24]
                    break

        if found_title:
            found_title = re.sub(r"[*＊]", "", found_title).strip()
            page_titles[p_num] = found_title

    return page_titles


def extract_title_from_xml(
    xml_path: Optional[str], max_len: int = 28
) -> Optional[str]:
    """OCR XML からそのページの代表的な見出し/タイトルテキストを推定する。"""
    if not xml_path or not os.path.isfile(xml_path):
        return None
    try:
        from kkocr.md_text_utils import is_non_heading_noise

        tree = ET.parse(xml_path)
        root = tree.getroot()
        candidates = []
        for line_elem in root.findall(".//LINE"):
            text = line_elem.get("STRING", "").strip()
            if not text or is_non_heading_noise(text):
                continue
            l_type = (line_elem.get("TYPE") or "").strip()
            if l_type in ("広告文字", "ノンブル", "柱", "ルビ"):
                continue
            try:
                w = float(line_elem.get("WIDTH", 0))
                h = float(line_elem.get("HEIGHT", 0))
                font_sz = min(w, h) if min(w, h) > 0 else max(w, h)
                is_title = 1 if "タイトル" in l_type else 0
                order = int(float(line_elem.get("ORDER", 0)))
                candidates.append((is_title, font_sz, -order, text))
            except ValueError:
                continue

        if not candidates:
            return None

        candidates.sort(key=lambda c: (-c[0], -c[1], c[2]))
        best_text = candidates[0][3]
        if len(best_text) > max_len:
            best_text = best_text[: max(1, max_len - 2)] + "…"
        return best_text
    except Exception:
        return None


def draw_personal_use_watermark_box(
    canvas_obj: Any,
    page_w: float,
    margin_r: float,
    margin_b: float,
    font_size: float,
) -> None:
    """ページ右下隅に半透明白座布団付きの「Personal Use Only」ウォーターマークを描画する。"""
    watermark_text = "Personal Use Only"
    font_name = "Helvetica-Bold"

    canvas_obj.saveState()
    try:
        text_w = pdfmetrics.stringWidth(watermark_text, font_name, font_size)
        pad_x = 4.0
        pad_y = 2.0

        box_x = page_w - margin_r - text_w - pad_x
        box_y = margin_b - pad_y
        box_w = text_w + pad_x * 2
        box_h = font_size + pad_y * 2

        if hasattr(canvas_obj, "setFillAlpha"):
            canvas_obj.setFillAlpha(0.55)
        canvas_obj.setFillColorRGB(1.0, 1.0, 1.0)
        canvas_obj.rect(box_x, box_y, box_w, box_h, fill=1, stroke=0)

        canvas_obj.setFont(font_name, font_size)
        if hasattr(canvas_obj, "setFillAlpha"):
            canvas_obj.setFillAlpha(0.60)
        canvas_obj.setFillColorRGB(0.25, 0.25, 0.25)
        canvas_obj.drawString(page_w - margin_r - text_w, margin_b, watermark_text)
    finally:
        canvas_obj.restoreState()


def apply_pdf_metadata(
    pdf_canvas: Any,
    title: str,
    token_info: Optional[Dict[str, str]],
) -> None:
    """PDF キャンバスに私的利用・トレーサビリティメタデータを設定する（PIIを含めない）。"""
    pdf_canvas.setTitle(title)
    pdf_canvas.setAuthor(PAF_METADATA_CREATOR)
    subj = (
        f"Personal Use Only - Private Copy / {token_info['payload'].replace(chr(10), ' | ')}"
        if token_info
        else "Personal Use Only - Private Copy / 私的使用のための複製限定・第三者への再配布禁止"
    )
    pdf_canvas.setSubject(subj)
    pdf_canvas.setCreator(PAF_METADATA_CREATOR)
    if hasattr(pdf_canvas, "setProducer"):
        pdf_canvas.setProducer(PAF_METADATA_CREATOR)
    pdf_canvas.setKeywords(
        f"Personal Use Only, Private Copy, Do Not Distribute, {token_info['doc_id']}"
        if token_info
        else "Personal Use Only, Private Copy, Do Not Distribute, 私的利用限定"
    )


PDF_MODE_MAP: Tuple[Tuple[str, str], ...] = (
    ("searchable", "検索できる原本画像PDF (サーチャブル)"),
    ("rendered", "文字を組み直した軽量PDF (Markdown組版)"),
    ("image", "画像のみのPDF (画像PDF)"),
)
PDF_MODE_MAP_EN: Tuple[Tuple[str, str], ...] = (
    ("searchable", "Searchable Original Image PDF"),
    ("rendered", "Reflowed Lightweight PDF (Markdown)"),
    ("image", "Image-only PDF"),
)


def resolve_pdf_mode_key(label: str) -> str:
    """UI表示ラベルまたはキーから pdf_mode キー ('searchable'/'rendered'/'image') を返す。"""
    txt = str(label or "").strip()
    for key, lbl in PDF_MODE_MAP + PDF_MODE_MAP_EN:
        if txt == lbl or txt.lower() == key:
            return key
    low = txt.lower()
    if "レンダリング" in txt or "組版" in txt or "rendered" in low or "reflowed" in low:
        return "rendered"
    if (
        "画像のみ" in txt
        or "単純画像" in txt
        or "画像pdf" in low
        or "image-only" in low
        or low == "image"
    ) and ("検索" not in txt and "サーチャブル" not in txt and "searchable" not in low):
        return "image"
    return "searchable"
