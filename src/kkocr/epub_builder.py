"""
PageAutoFlow - EPUB 3.0 電子書籍ビルダー (リフロー型 / 検索可能固定レイアウト型 両対応)

外部ライブラリに依存せず、Python標準ライブラリ（zipfile / xml.etree / html）のみで
完全な EPUB 3.0 規格準拠の電子書籍ファイルを生成するモジュール。
固定レイアウト型でも OCR の座標情報を利用して透明テキストレイヤーを配置し、
原本の見た目のままテキスト検索・選択・コピーを可能にします。
"""
import io
import os
import re
import uuid
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

from PIL import Image, ImageDraw

from kkocr.builders.epub_css import generate_epub_css
from kkocr.builders.epub_xhtml import (
    TocItem,
    escape_html,
    format_inline_markdown,
    render_markdown_to_xhtml_sections,
)
from kkocr.config import normalize_text_watermark_mode
from kkocr.constants import DIR_TEMP_CAPTURES, DIR_TEMP_OUT, PAF_METADATA_CREATOR
from kkocr.logger import get_logger
from kkocr.md_layout_utils import (
    extract_page_layout_blocks,
    filter_equation_blocks_and_suppressed_lines,
    is_excluded_page_line,
    is_line_suppressed_by_equation_for_pdf,
    is_raw_page_likely_toc,
)
from kkocr.output_common import (
    collect_image_files,
    extract_page_titles_from_markdown,
    extract_title_from_markdown,
    extract_title_from_xml,
    find_matching_xml,
)
from kkocr.security import (
    _create_zw_sequence,
    encode_zero_width_steganography,
    generate_qr_image,
    generate_traceability_token,
)

logger = get_logger("kkocr.epub_builder")


def _burn_in_traceability_stamp(
    img: Image.Image,
    token_info: Dict[str, str],
) -> Image.Image:
    """
    固定レイアウト用画像右下隅に不可逆なトレーサビリティスタンプ（QRコード）を合成する。
    画像ファイルを直接取り出しても識別子が残るようにする。
    """
    w, h = img.size
    qr_size = max(56, int(min(w, h) * 0.08))
    qr_size = min(qr_size, 140)

    qr_img = generate_qr_image(token_info["payload"], box_size=3, border=1)
    qr_img = qr_img.resize((qr_size, qr_size), Image.Resampling.LANCZOS).convert("RGBA")

    orig_mode = img.mode
    stamped = img.convert("RGBA")
    overlay = Image.new("RGBA", stamped.size, (255, 255, 255, 0))
    draw = ImageDraw.Draw(overlay)

    margin = max(10, int(min(w, h) * 0.015))
    total_w = qr_size + 8
    total_h = qr_size + 8

    box_x = w - margin - total_w
    box_y = h - margin - total_h

    # 白の半透明背景 (Alpha 190)
    draw.rectangle([box_x, box_y, box_x + total_w, box_y + total_h], fill=(255, 255, 255, 195))
    overlay.paste(qr_img, (box_x + 4, box_y + 4))

    result = Image.alpha_composite(stamped, overlay)
    if orig_mode in ("RGB", "L"):
        return result.convert(orig_mode)
    return result


_escape = escape_html
_find_matching_xml = find_matching_xml
_extract_title_from_markdown = extract_title_from_markdown
_format_inline_markdown = format_inline_markdown
_extract_page_titles_from_markdown = extract_page_titles_from_markdown


def _extract_title_from_xml(xml_path: Optional[str]) -> Optional[str]:
    return extract_title_from_xml(xml_path, max_len=30)


def _markdown_to_xhtml_sections(
    markdown_text: str,
    image_collector: Optional[List[Tuple[str, str]]] = None,
    base_dir: Optional[str] = None,
) -> Tuple[List[Tuple[str, str]], List[TocItem]]:
    """
    Markdown テキストを解析し、大見出し (# ...) 単位で分割した
    (セクション見出し, XHTML本文) のリストと、
    h1, h2, h3 の階層構造を持った目次 (List[TocItem]) を生成する。
    """
    return render_markdown_to_xhtml_sections(
        markdown_text,
        image_collector=image_collector,
        base_dir=base_dir,
    )


def _embed_xhtml_steganography(sec_html: str, secret_token: str) -> str:
    """
    XHTML 本文へゼロ幅不可視文字ステガノグラフィを安全に埋め込む。
    <table> タグの直後など構造要素間にテキストノードが挟まらないよう、
    テキスト要素（h1〜h3 / p / li）の閉じタグ直前へ挿入し、
    テキスト要素がない場合は末尾（<table> 外側）へ付与する。
    """
    zw_seq = _create_zw_sequence(secret_token)
    m = re.search(r"</(?:h[1-3]|p|li)>", sec_html)
    if m:
        pos = m.start()
        return sec_html[:pos] + zw_seq + sec_html[pos:]
    if "<table" in sec_html:
        return sec_html + "\n" + zw_seq
    return encode_zero_width_steganography(sec_html, secret_token)


def _generate_css(is_vertical: bool) -> str:
    """縦書き・横書きに応じた電子書籍用 CSS を生成する"""
    return generate_epub_css(is_vertical)


def _generate_fixed_layout_page_xhtml(
    img_name: str,
    page_num: int,
    width: int,
    height: int,
    xml_path: Optional[str] = None,
) -> str:
    """
    固定レイアウト用の XHTML ページを生成する。
    XML が存在する場合は、各行の座標に合わせた不可視テキスト（透明テキスト）スパンを重ね、
    EPUB リーダー上で原本の見た目のままテキスト検索・選択を可能にする。
    """
    spans: List[str] = []
    if xml_path and os.path.isfile(xml_path):
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
            page_elem = root.find("PAGE")
            if page_elem is None:
                page_elem = root

            try:
                page_w = int(float(page_elem.get("WIDTH", width)))
            except (TypeError, ValueError):
                page_w = int(width)
            try:
                page_h = int(float(page_elem.get("HEIGHT", height)))
            except (TypeError, ValueError):
                page_h = int(height)

            is_toc_candidate = is_raw_page_likely_toc(page_elem)
            layout_blocks = extract_page_layout_blocks(
                page_elem, is_toc_candidate=is_toc_candidate
            )
            strict_exclusion_rects = layout_blocks.strict_exclusion_rects
            header_exclusion_rects = layout_blocks.header_exclusion_rects
            line_to_tb = layout_blocks.line_to_tb
            valid_equation_blocks: List[Any] = []
            if layout_blocks.equation_blocks:
                valid_equation_blocks, _ = filter_equation_blocks_and_suppressed_lines(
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

                try:
                    lx = float(line_elem.get("X", 0))
                    ly = float(line_elem.get("Y", 0))
                    lw = float(line_elem.get("WIDTH", 0))
                    lh = float(line_elem.get("HEIGHT", 0))
                except ValueError:
                    continue

                if lw <= 0 or lh <= 0:
                    continue

                if is_excluded_page_line(
                    text,
                    l_type,
                    int(lx),
                    int(ly),
                    int(lw),
                    int(lh),
                    page_w,
                    page_h,
                    is_toc_candidate,
                    strict_exclusion_rects,
                    header_exclusion_rects,
                    None,
                ):
                    continue

                # 数式ブロック上の低信頼度（文字化け）行のみ透明テキスト層から抑止
                if valid_equation_blocks and is_line_suppressed_by_equation_for_pdf(
                    lx, ly, lw, lh, conf, valid_equation_blocks
                ):
                    continue

                is_vert = lh > (lw * 1.1)
                wm_style = "writing-mode: vertical-rl; -webkit-writing-mode: vertical-rl; -epub-writing-mode: vertical-rl;" if is_vert else "writing-mode: horizontal-tb;"
                fsize = max(1.0, (lw if is_vert else lh) * 0.95)

                span_html = (
                    f'    <span class="ocr-text" style="left: {lx:.1f}px; top: {ly:.1f}px; '
                    f'width: {lw:.1f}px; height: {lh:.1f}px; font-size: {fsize:.1f}px; line-height: {fsize:.1f}px; {wm_style}">'
                    f'{_escape(text)}</span>'
                )
                spans.append(span_html)
        except Exception as e:
            logger.warning("固定レイアウトテキスト埋め込みエラー (%s): %s", xml_path, e, exc_info=True)

    text_layer = "\n".join(spans)

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xml:lang="ja">
<head>
  <meta charset="UTF-8"/>
  <title>ページ {page_num}</title>
  <meta name="viewport" content="width={width}, height={height}"/>
  <style>
    html, body {{
      margin: 0;
      padding: 0;
      width: {width}px;
      height: {height}px;
      background-color: #ffffff;
      overflow: hidden;
    }}
    .page-container {{
      position: relative;
      width: {width}px;
      height: {height}px;
    }}
    .page-img {{
      position: absolute;
      left: 0;
      top: 0;
      width: {width}px;
      height: {height}px;
      object-fit: fill;
      user-select: none;
      -webkit-user-select: none;
    }}
    .ocr-layer {{
      position: absolute;
      left: 0;
      top: 0;
      width: {width}px;
      height: {height}px;
      pointer-events: auto;
    }}
    .ocr-text {{
      position: absolute;
      color: transparent;
      opacity: 0.001;
      white-space: nowrap;
      overflow: hidden;
      transform-origin: 0 0;
      display: inline-block;
    }}
    ::selection {{
      background: rgba(0, 102, 204, 0.35);
      color: transparent;
    }}
    .watermark-corner {{
      position: absolute;
      right: 8px;
      bottom: 5px;
      font-family: sans-serif;
      font-size: 11px;
      font-weight: bold;
      line-height: 1.0;
      color: rgba(60, 60, 60, 0.60);
      background: rgba(255, 255, 255, 0.55);
      padding: 1px 4px;
      border-radius: 2px;
      pointer-events: none;
      user-select: none;
      -webkit-user-select: none;
      z-index: 10;
    }}
  </style>
</head>
<body>
  <div class="page-container">
    <img src="images/{img_name}" alt="ページ {page_num}" class="page-img"/>
    <div class="ocr-layer">
{text_layer}
    </div>
    <div class="watermark-corner">Personal Use Only</div>
  </div>
</body>
</html>"""


def _read_epub_image_bytes(
    img_p: str, show_qr_stamp: bool, token_info: Optional[Dict[str, str]]
) -> bytes:
    """EPUB 埋め込み用の画像バイト列を取得する（必要に応じてQRスタンプを合成）。"""
    if not show_qr_stamp or not token_info:
        with open(img_p, "rb") as fi:
            return fi.read()
    try:
        with Image.open(img_p) as im:
            stamped = _burn_in_traceability_stamp(im, token_info)
            buf = io.BytesIO()
            ext_l = Path(img_p).suffix.lower()
            fmt = "JPEG" if ext_l in (".jpg", ".jpeg") else "PNG"
            if fmt == "JPEG":
                if stamped.mode != "RGB":
                    stamped = stamped.convert("RGB")
                stamped.save(buf, format=fmt, quality=92)
            else:
                stamped.save(buf, format=fmt)
            return buf.getvalue()
    except Exception as e:
        logger.warning("画像スタンプ合成エラー (%s): %s", img_p, e)
        with open(img_p, "rb") as fi:
            return fi.read()


def _write_fixed_layout_pages(
    zf: zipfile.ZipFile,
    image_files: List[str],
    ocr_dir: str,
    image_dir: str,
    markdown_text: str,
    cover_img_name: Optional[str],
    show_qr_stamp: bool,
    token_info: Optional[Dict[str, str]],
    manifest_items: List[str],
    spine_items: List[str],
    nav_toc_items: List[TocItem],
    cur_step: int,
    total_steps: int,
    on_progress: Optional[Callable[[int, int, str], None]],
) -> int:
    """固定レイアウト型（検索可能な透明テキストレイヤー付き）のページ群を ZIP へ書き込む。"""
    page_titles_from_md = _extract_page_titles_from_markdown(markdown_text, len(image_files))
    try:
        from kkocr.markdown_builder import extract_page_headings_map

        structured_headings = extract_page_headings_map(ocr_dir, image_dir)
        for p_idx, h_title in structured_headings.items():
            if p_idx not in page_titles_from_md or p_idx > 1:
                page_titles_from_md[p_idx] = h_title
    except Exception as e:
        logger.debug("EPUB見出しマップ補完をスキップしました: %s", e)

    for idx, img_path in enumerate(image_files, 1):
        cur_step += 1
        if on_progress:
            on_progress(cur_step, total_steps, f"固定レイアウトページを生成中: {idx}/{len(image_files)}")

        with Image.open(img_path) as im:
            w, h = im.size

        ext = Path(img_path).suffix.lower()
        m_type = "image/jpeg" if ext in (".jpg", ".jpeg") else "image/png"
        stored_img_name = f"page_{idx:04d}{ext}"
        if idx > 1 or not cover_img_name:
            zf.writestr(
                f"OEBPS/images/{stored_img_name}",
                _read_epub_image_bytes(img_path, show_qr_stamp, token_info),
                compress_type=zipfile.ZIP_DEFLATED,
            )
            manifest_items.append(
                f'<item id="img_{idx:04d}" href="images/{stored_img_name}" media-type="{m_type}"/>'
            )
        else:
            stored_img_name = cover_img_name

        xml_path = _find_matching_xml(img_path, ocr_dir)
        page_id = f"p_{idx:04d}"
        page_xhtml_name = f"page_{idx:04d}.xhtml"
        page_xhtml = _generate_fixed_layout_page_xhtml(
            img_name=stored_img_name,
            page_num=idx,
            width=w,
            height=h,
            xml_path=xml_path,
        )

        zf.writestr(f"OEBPS/{page_xhtml_name}", page_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        manifest_items.append(
            f'<item id="{page_id}" href="{page_xhtml_name}" media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'<itemref idref="{page_id}"/>')

        if idx == 1 and cover_img_name:
            toc_label = "表紙"
        elif idx in page_titles_from_md:
            toc_label = f"p.{idx}: {page_titles_from_md[idx]}"
        else:
            xml_title = _extract_title_from_xml(xml_path)
            toc_label = f"p.{idx}: {xml_title}" if xml_title else f"ページ {idx}"

        nav_toc_items.append(TocItem(title=toc_label, href=page_xhtml_name, level=1))
    return cur_step


def _write_reflow_sections(
    zf: zipfile.ZipFile,
    markdown_text: str,
    title: str,
    cover_img_name: Optional[str],
    token_info: Optional[Dict[str, str]],
    manifest_items: List[str],
    spine_items: List[str],
    nav_toc_items: List[TocItem],
    cur_step: int,
    total_steps: int,
    on_progress: Optional[Callable[[int, int, str], None]],
    base_dir: Optional[str] = None,
    text_watermark_mode: str = "none",
) -> int:
    """リフロー型（テキスト主体）の表紙および各章 XHTML を ZIP へ書き込む。"""
    if cover_img_name:
        cover_xhtml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ja">
<head>
  <meta charset="UTF-8"/>
  <title>表紙</title>
  <link rel="stylesheet" type="text/css" href="style.css"/>
  <style>
    body {{ margin: 0; padding: 0; text-align: center; display: flex; flex-direction: column; justify-content: center; align-items: center; height: 100vh; writing-mode: horizontal-tb; -webkit-writing-mode: horizontal-tb; -epub-writing-mode: horizontal-tb; }}
    img {{ max-width: 100%; max-height: 92%; object-fit: contain; }}
    .cover-notice {{ margin-top: 6px; font-size: 9px; color: rgba(120, 120, 120, 0.55); font-family: sans-serif; }}
  </style>
</head>
<body epub:type="cover">
  <div>
    <img src="images/{cover_img_name}" alt="{_escape(title)}" class="cover-img"/>
    <div class="cover-notice">Personal Use Only — 私的使用のための複製限定（第三者への譲渡・共有・再配布禁止）</div>
  </div>
  <div class="watermark-corner">Personal Use Only</div>
</body>
</html>"""
        zf.writestr("OEBPS/cover.xhtml", cover_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        manifest_items.append(
            '<item id="cover-page" href="cover.xhtml" media-type="application/xhtml+xml"/>'
        )
        spine_items.append('<itemref idref="cover-page"/>')
        nav_toc_items.append(TocItem(title="表紙", href="cover.xhtml", level=1))

    reflow_images: List[Tuple[str, str]] = []
    sections, reflow_toc_items = _markdown_to_xhtml_sections(
        markdown_text, image_collector=reflow_images, base_dir=base_dir
    )
    for img_idx, (src_path, epub_href) in enumerate(reflow_images, 1):
        ext = Path(epub_href).suffix.lower()
        media_type = (
            "image/jpeg"
            if ext in (".jpg", ".jpeg")
            else "image/webp"
            if ext == ".webp"
            else "image/gif"
            if ext == ".gif"
            else "image/png"
        )
        zf.write(src_path, f"OEBPS/{epub_href}", compress_type=zipfile.ZIP_DEFLATED)
        manifest_items.append(
            f'<item id="fig_{img_idx:03d}" href="{epub_href}" media-type="{media_type}"/>'
        )

    total_secs = len(sections)
    for idx, (sec_title, sec_html) in enumerate(sections, 1):
        cur_step += 1
        if on_progress:
            on_progress(cur_step, total_steps, f"リフロー章を生成中: {sec_title}")

        sec_id = f"sec_{idx:03d}"
        sec_file = f"sec_{idx:03d}.xhtml"

        # リフローゼロ幅文字は text_watermark_mode == "tail" 時のみ最終セクション末尾1箇所に単一埋め込み
        if token_info and text_watermark_mode == "tail" and idx == total_secs:
            sec_html = _embed_xhtml_steganography(sec_html, token_info["payload"])

        colophon_html = ""
        if idx == total_secs:
            if token_info:
                label_part = (
                    f" / LABEL: {_escape(token_info['label'])}"
                    if token_info.get("label")
                    else ""
                )
                colophon_html = (
                    '\n<p class="colophon-notice">※ 本データは私的使用目的（Personal Use Only）で生成されました。第三者への譲渡・共有・再配布を禁じます。<br/>'
                    f'DOC: {_escape(token_info["doc_id"])} / 作成日時: {_escape(token_info["date"])}{label_part}</p>'
                )
            else:
                colophon_html = '\n<p class="colophon-notice">※ 本データは私的使用目的（Personal Use Only）で生成されました。第三者への譲渡・共有・再配布を禁じます。</p>'

        sec_xhtml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ja">
<head>
  <meta charset="UTF-8"/>
  <title>{_escape(sec_title)}</title>
  <link rel="stylesheet" type="text/css" href="style.css"/>
</head>
<body>
{sec_html}{colophon_html}
  <div class="watermark-corner">Personal Use Only</div>
</body>
</html>"""
        zf.writestr(f"OEBPS/{sec_file}", sec_xhtml, compress_type=zipfile.ZIP_DEFLATED)
        manifest_items.append(
            f'<item id="{sec_id}" href="{sec_file}" media-type="application/xhtml+xml"/>'
        )
        spine_items.append(f'<itemref idref="{sec_id}"/>')

    nav_toc_items.extend(reflow_toc_items)
    return cur_step


def _write_epub_package_metadata(
    zf: zipfile.ZipFile,
    *,
    book_uuid: str,
    mod_time: str,
    title: str,
    author: str,
    mode: str,
    progression: str,
    token_info: Optional[Dict[str, str]],
    manifest_items: List[str],
    spine_items: List[str],
    nav_toc_items: List[TocItem],
) -> None:
    """EPUB 3 ナビゲーション文書 (nav.xhtml)、NCX (toc.ncx)、パッケージ文書 (content.opf) を書き込む。"""
    ol_items = "\n".join([item.to_nav_html() for item in nav_toc_items])
    nav_xhtml = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE html>
<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" xml:lang="ja">
<head>
  <meta charset="UTF-8"/>
  <title>目次</title>
  <link rel="stylesheet" type="text/css" href="style.css"/>
</head>
<body>
  <nav epub:type="toc" id="toc">
    <h1>目次</h1>
    <ol>
{ol_items}
    </ol>
  </nav>
</body>
</html>"""
    zf.writestr("OEBPS/nav.xhtml", nav_xhtml, compress_type=zipfile.ZIP_DEFLATED)

    ncx_points = []
    ncx_order = 1
    for item in nav_toc_items:
        point_xml, ncx_order = item.to_ncx_xml(ncx_order)
        ncx_points.append(point_xml)
    nav_map_content = "\n".join(ncx_points)

    # content.opf / toc.ncx の作成者は PII を含めない固定値にする
    fixed_creator = PAF_METADATA_CREATOR
    _ = author

    toc_ncx = f"""<?xml version="1.0" encoding="UTF-8"?>
<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">
  <head>
    <meta name="dtb:uid" content="urn:uuid:{book_uuid}"/>
    <meta name="dtb:depth" content="3"/>
    <meta name="dtb:totalPageCount" content="0"/>
    <meta name="dtb:maxPageNumber" content="0"/>
  </head>
  <docTitle>
    <text>{_escape(title)}</text>
  </docTitle>
  <docAuthor>
    <text>{_escape(fixed_creator)}</text>
  </docAuthor>
  <navMap>
{nav_map_content}
  </navMap>
</ncx>"""
    zf.writestr("OEBPS/toc.ncx", toc_ncx, compress_type=zipfile.ZIP_DEFLATED)

    meta_layout = (
        """    <meta property="rendition:layout">pre-paginated</meta>
    <meta property="rendition:orientation">auto</meta>
    <meta property="rendition:spread">auto</meta>"""
        if mode == "fixed"
        else """    <meta property="rendition:layout">reflowable</meta>"""
    )

    manifest_str = "\n    ".join(manifest_items)
    spine_str = "\n    ".join(spine_items)

    rights_str = (
        f"Personal Use Only | {token_info['payload'].replace(chr(10), ' | ')}"
        if token_info
        else "Personal Use Only - Private Copy (Redistribution Prohibited / 私的使用のための複製限定・第三者への再配布禁止)"
    )

    content_opf = f"""<?xml version="1.0" encoding="UTF-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id" prefix="rendition: http://www.idpf.org/vocab/rendition/#" xml:lang="ja">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:identifier id="pub-id">urn:uuid:{book_uuid}</dc:identifier>
    <dc:title>{_escape(title)}</dc:title>
    <dc:language>ja</dc:language>
    <dc:creator>{_escape(fixed_creator)}</dc:creator>
    <dc:rights>{_escape(rights_str)}</dc:rights>
    <meta property="dcterms:modified">{mod_time}</meta>
{meta_layout}
  </metadata>
  <manifest>
    {manifest_str}
  </manifest>
  <spine toc="ncx" page-progression-direction="{progression}">
    {spine_str}
  </spine>
</package>"""
    zf.writestr("OEBPS/content.opf", content_opf, compress_type=zipfile.ZIP_DEFLATED)


def build_epub(
    image_dir: str = DIR_TEMP_CAPTURES,
    ocr_dir: str = DIR_TEMP_OUT,
    markdown_text: str = "",
    output_epub_path: str = "output/book.epub",
    is_vertical: bool = True,
    mode: str = "reflow",  # "reflow" または "fixed"
    title: Optional[str] = None,
    author: str = PAF_METADATA_CREATOR,
    show_qr_stamp: bool = True,
    enable_traceability: bool = True,
    custom_label: str = "",
    text_watermark_mode: str = "none",
    on_progress: Optional[Callable[[int, int, str], None]] = None,
) -> str:
    """
    キャプチャ画像と OCR 結果から EPUB 3.0 電子書籍を生成する。
    固定レイアウト型でも OCR XML の座標情報を活用し、不可視テキストを埋め込むことで
    原本の画像表示のままテキスト検索・選択・コピーが可能です。
    """
    out_path = Path(output_epub_path).resolve()
    out_path.parent.mkdir(parents=True, exist_ok=True)

    normalized_wm_mode = normalize_text_watermark_mode(text_watermark_mode)
    token_info = (
        generate_traceability_token(custom_label=custom_label)
        if enable_traceability
        else None
    )

    if not title:
        title = _extract_title_from_markdown(markdown_text, default_title=out_path.stem)

    book_uuid = str(uuid.uuid4())
    mod_time = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    image_files = collect_image_files(image_dir)
    progression = "rtl" if is_vertical else "ltr"
    total_steps = len(image_files) + 5
    cur_step = 0

    if on_progress:
        cur_step += 1
        on_progress(cur_step, total_steps, "EPUBパッケージ構造を準備中...")

    with zipfile.ZipFile(out_path, "w") as zf:
        zf.writestr("mimetype", b"application/epub+zip", compress_type=zipfile.ZIP_STORED)

        container_xml = """<?xml version="1.0" encoding="UTF-8"?>
<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">
  <rootfiles>
    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>
  </rootfiles>
</container>"""
        zf.writestr("META-INF/container.xml", container_xml, compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr("OEBPS/style.css", _generate_css(is_vertical), compress_type=zipfile.ZIP_DEFLATED)

        manifest_items: List[str] = [
            '<item id="style" href="style.css" media-type="text/css"/>',
            '<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
            '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
        ]
        spine_items: List[str] = []
        nav_toc_items: List[TocItem] = []

        cover_img_name = None
        if image_files:
            first_img_path = image_files[0]
            cover_ext = Path(first_img_path).suffix.lower()
            if cover_ext in (".jpg", ".jpeg"):
                cover_media, cover_img_name = "image/jpeg", "cover.jpg"
            else:
                cover_media, cover_img_name = "image/png", "cover.png"

            zf.writestr(
                f"OEBPS/images/{cover_img_name}",
                _read_epub_image_bytes(first_img_path, show_qr_stamp, token_info),
                compress_type=zipfile.ZIP_DEFLATED,
            )
            manifest_items.append(
                f'<item id="cover-img" href="images/{cover_img_name}" media-type="{cover_media}" properties="cover-image"/>'
            )

        if mode == "fixed":
            cur_step = _write_fixed_layout_pages(
                zf, image_files, ocr_dir, image_dir, markdown_text,
                cover_img_name, show_qr_stamp, token_info,
                manifest_items, spine_items, nav_toc_items,
                cur_step, total_steps, on_progress,
            )
        else:
            reflow_base_dir = image_dir if image_dir and os.path.isdir(image_dir) else str(out_path.parent)
            cur_step = _write_reflow_sections(
                zf, markdown_text, title, cover_img_name, token_info,
                manifest_items, spine_items, nav_toc_items,
                cur_step, total_steps, on_progress,
                base_dir=reflow_base_dir,
                text_watermark_mode=normalized_wm_mode,
            )

        _write_epub_package_metadata(
            zf,
            book_uuid=book_uuid,
            mod_time=mod_time,
            title=title,
            author=author,
            mode=mode,
            progression=progression,
            token_info=token_info,
            manifest_items=manifest_items,
            spine_items=spine_items,
            nav_toc_items=nav_toc_items,
        )

    if on_progress:
        on_progress(total_steps, total_steps, "EPUB電子書籍の生成が完了しました。")

    return str(out_path)
