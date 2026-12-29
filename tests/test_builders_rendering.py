"""下流ビルダー（EPUB / Markdown組版PDF / ステガノグラフィ / プレーンテキスト展開）の表・画像レンダリングテスト。"""

import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pypdf
from PIL import Image

from kkocr.builders.epub_css import generate_epub_css
from kkocr.builders.epub_xhtml import render_markdown_to_xhtml_sections
from kkocr.builders.table_renderer_utils import (
    is_equation_alt,
    parse_gfm_table,
    parse_html_table,
    render_table_to_plain_text,
    render_table_to_xhtml,
    resolve_image_path,
)
from kkocr.epub_builder import build_epub
from kkocr.markdown_pdf_builder import _parse_markdown_pdf_line, build_markdown_pdf
from kkocr.ocr_engine import strip_markdown_to_plain_text
from kkocr.security import (
    _ZW_0,
    _ZW_1,
    _ZW_SEP,
    decode_zero_width_steganography,
    encode_zero_width_steganography,
    generate_traceability_token,
)


def _create_dummy_png(path: Path, size: tuple[int, int] = (240, 80)) -> None:
    """テスト用ダミー PNG 画像を生成する。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.new("RGB", size, color=(235, 240, 250))
    img.save(path, format="PNG")


def test_table_renderer_utils_gfm_and_html_sanitize() -> None:
    """GFM 表と結合セル・危険タグ混入 HTML 表が安全にパースされ整形式 XHTML になること。"""
    gfm_lines = [
        "| 項目 | 値\\|備考 |",
        "| --- | :---: |",
        "| A | 100<br/>円 |",
    ]
    gfm = parse_gfm_table(gfm_lines)
    assert gfm is not None
    assert gfm.num_rows == 2
    assert gfm.num_cols == 2
    gfm_xhtml = render_table_to_xhtml(gfm)
    root_gfm = ET.fromstring(gfm_xhtml)
    assert root_gfm.tag == "table"
    assert "値|備考" in render_table_to_plain_text(gfm)

    html_src = (
        '<table onclick="evil()">'
        "<thead><tr><th colspan=\"2\" style=\"color:red\">総合集計</th></tr></thead>"
        "<tbody>"
        '<tr><td rowspan="2">区分A<br>詳細</td><td>10<script>alert(1)</script></td></tr>'
        "<tr><td>20</td></tr>"
        "</tbody></table>"
    )
    parsed_html = parse_html_table(html_src)
    assert parsed_html is not None
    assert parsed_html.num_rows == 3
    assert parsed_html.num_cols == 2

    html_xhtml = render_table_to_xhtml(parsed_html)
    assert "onclick" not in html_xhtml
    assert "style=" not in html_xhtml
    assert "script" not in html_xhtml
    assert "alert(1)" not in html_xhtml
    assert 'colspan="2"' in html_xhtml
    assert 'rowspan="2"' in html_xhtml
    assert "<br/>" in html_xhtml
    # 整形式 XML としてパース可能であること
    root_html = ET.fromstring(html_xhtml)
    assert root_html.tag == "table"


def test_resolve_image_path_base_dir_fallback(tmp_path: Path) -> None:
    """相対パス画像が base_dir および親ディレクトリからフォールバック解決されること。"""
    captures_dir = tmp_path / "captures"
    assets_dir = tmp_path / "assets"
    captures_dir.mkdir()
    eq_img = assets_dir / "page_0001_equation_01.png"
    _create_dummy_png(eq_img)

    # base_dir の親配下にある相対パスを解決できること
    resolved = resolve_image_path("assets/page_0001_equation_01.png", base_dir=str(captures_dir))
    assert resolved is not None
    assert Path(resolved).resolve() == eq_img.resolve()

    # 存在しないファイルや URL は None
    assert resolve_image_path("assets/missing.png", base_dir=str(captures_dir)) is None
    assert resolve_image_path("https://example.com/a.png", base_dir=str(captures_dir)) is None
    assert is_equation_alt("数式 (2.3)") is True
    assert is_equation_alt("図解") is False


def test_epub_xhtml_tables_equations_and_css(tmp_path: Path) -> None:
    """EPUB XHTML が GFM/HTML 結合セル表と数式/図版ボックスを正しく出力し、CSS が定義されていること。"""
    assets_dir = tmp_path / "assets"
    eq_img = assets_dir / "eq_01.png"
    fig_img = assets_dir / "fig_01.png"
    _create_dummy_png(eq_img, size=(200, 60))
    _create_dummy_png(fig_img, size=(300, 200))

    md = (
        "# 解析結果\n\n"
        "| 項目 | 数値 |\n"
        "| --- | --- |\n"
        "| Alpha | 1 |\n\n"
        "<table>\n"
        "<thead><tr><th colspan=\"2\">結合ヘッダ</th></tr></thead>\n"
        "<tbody>\n"
        "<tr><td rowspan=\"2\">分類X</td><td>値1</td></tr>\n"
        "<tr><td>値2</td></tr>\n"
        "</tbody>\n"
        "</table>\n\n"
        "![数式 (1.1)](assets/eq_01.png)\n\n"
        "![図解](assets/fig_01.png)\n"
    )
    collector: list[tuple[str, str]] = []
    sections, _ = render_markdown_to_xhtml_sections(
        md, image_collector=collector, base_dir=str(tmp_path)
    )
    body = sections[0][1]

    # 生エスケープされていないこと
    assert "&lt;table&gt;" not in body
    assert "<table>" in body
    assert 'colspan="2"' in body
    assert 'rowspan="2"' in body
    assert '<div class="equation-box"><img src="images/fig_001.png" alt="数式 (1.1)"/></div>' in body
    assert '<div class="figure-box"><img src="images/fig_002.png" alt="図解"/></div>' in body
    assert len(collector) == 2

    # XHTML 全体が XML 整形式であること
    wrapped = f'<div xmlns="http://www.w3.org/1999/xhtml">{body}</div>'
    ET.fromstring(wrapped)

    # CSS に必要スタイルが含まれること
    for is_vert in (True, False):
        css = generate_epub_css(is_vertical=is_vert)
        assert ".figure-box" in css
        assert ".equation-box" in css
        assert "border-collapse: collapse;" in css
        assert "writing-mode: horizontal-tb;" in css
        assert "max-width: 100%;" in css
        assert "height: auto;" in css


def test_epub_reflow_steganography_preserves_table_wellformed(tmp_path: Path) -> None:
    """Reflow EPUB で先頭が <table> でも電子透かし挿入がタグ構造を壊さず復号できること。"""
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    md = (
        "<table>\n"
        "<thead><tr><th>列A</th><th>列B</th></tr></thead>\n"
        "<tbody><tr><td>データ1</td><td>データ2</td></tr></tbody>\n"
        "</table>\n"
    )
    out_epub = tmp_path / "out" / "table_only.epub"
    result_path = build_epub(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        markdown_text=md,
        output_epub_path=str(out_epub),
        is_vertical=True,
        mode="reflow",
        title="表のみテスト",
        show_qr_stamp=False,
        enable_traceability=True,
        text_watermark_mode="tail",
    )

    with zipfile.ZipFile(result_path, "r") as zf:
        sec1 = zf.read("OEBPS/sec_001.xhtml").decode("utf-8")
        # 整形式 XHTML であること
        ET.fromstring(sec1)
        # <table> と <thead> の間にゼロ幅文字が挟まっていないこと
        between_table_thead = sec1.split("<table>", 1)[1].split("<thead>", 1)[0]
        assert _ZW_SEP not in between_table_thead
        # 電子透かしが正常復号できること
        decoded = decode_zero_width_steganography(sec1)
        assert decoded is not None
        assert "[PAF-v2]" in decoded

    # 既定の text_watermark_mode="none" では本文にゼロ幅文字を埋め込まないこと
    out_epub_none = tmp_path / "out" / "table_only_none.epub"
    result_none = build_epub(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        markdown_text=md,
        output_epub_path=str(out_epub_none),
        is_vertical=True,
        mode="reflow",
        title="表のみテスト(透かしなし)",
        show_qr_stamp=False,
        enable_traceability=True,
    )
    with zipfile.ZipFile(result_none, "r") as zf:
        sec1_none = zf.read("OEBPS/sec_001.xhtml").decode("utf-8")
        assert decode_zero_width_steganography(sec1_none) is None


def test_epub_fixed_layout_excludes_noise_blocks(tmp_path: Path) -> None:
    """Fixed EPUB の透明テキスト層からノンブル・ルビ・広告・柱が除外され本文のみ残ること。"""
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    p1 = img_dir / "page_0001.png"
    _create_dummy_png(p1, size=(1000, 1400))

    xml1 = ocr_dir / "page_0001.xml"
    xml1.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<OCRDATASET>\n"
        '  <PAGE IMAGENAME="page_0001.png" WIDTH="1000" HEIGHT="1400">\n'
        '    <BLOCK TYPE="ノンブル" X="480" Y="1330" WIDTH="40" HEIGHT="30">\n'
        '      <LINE ORDER="1" TYPE="ノンブル" STRING="12" X="480" Y="1330" WIDTH="40" HEIGHT="30"/>\n'
        "    </BLOCK>\n"
        '    <BLOCK TYPE="柱" X="80" Y="20" WIDTH="300" HEIGHT="24">\n'
        '      <LINE ORDER="2" TYPE="柱" STRING="第1章 ランニングヘッダー" X="80" Y="20" WIDTH="300" HEIGHT="24"/>\n'
        "    </BLOCK>\n"
        '    <BLOCK TYPE="広告" X="100" Y="1200" WIDTH="400" HEIGHT="80">\n'
        '      <LINE ORDER="3" TYPE="広告文字" STRING="今すぐ購入キャンペーン" X="100" Y="1200" WIDTH="400" HEIGHT="80"/>\n'
        "    </BLOCK>\n"
        '    <BLOCK TYPE="ルビ" X="120" Y="200" WIDTH="40" HEIGHT="12"/>\n'
        '    <TEXTBLOCK CONF="0.95">\n'
        '      <LINE ORDER="4" TYPE="ルビ" STRING="かんじ" X="120" Y="200" WIDTH="40" HEIGHT="12"/>\n'
        '      <LINE ORDER="5" TYPE="本文" STRING="これは残るべき本文テキストです。" X="120" Y="230" WIDTH="600" HEIGHT="28"/>\n'
        "    </TEXTBLOCK>\n"
        "  </PAGE>\n"
        "</OCRDATASET>\n",
        encoding="utf-8",
    )

    out_epub = tmp_path / "out" / "fixed_filter.epub"
    result_path = build_epub(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        markdown_text="",
        output_epub_path=str(out_epub),
        is_vertical=False,
        mode="fixed",
        title="除外フィルタ検証",
        show_qr_stamp=False,
        enable_traceability=False,
    )

    with zipfile.ZipFile(result_path, "r") as zf:
        page1_xhtml = zf.read("OEBPS/page_0001.xhtml").decode("utf-8")
        assert "これは残るべき本文テキストです。" in page1_xhtml
        assert ">12<" not in page1_xhtml
        assert "ランニングヘッダー" not in page1_xhtml
        assert "今すぐ購入キャンペーン" not in page1_xhtml
        assert "かんじ" not in page1_xhtml


def test_markdown_pdf_builder_tables_and_images_horizontal_and_vertical(tmp_path: Path) -> None:
    """Markdown 組版 PDF が横書き・縦書き双方で GFM/HTML 表・数式画像・欠損フォールバックを描画できること。"""
    parsed_eq = _parse_markdown_pdf_line("![数式 (2.1)](assets/eq.png)")
    assert parsed_eq["kind"] == "image"
    assert parsed_eq["is_equation"] is True

    parsed_fig = _parse_markdown_pdf_line("![図解](assets/fig.png)")
    assert parsed_fig["kind"] == "image"
    assert parsed_fig["is_equation"] is False

    captures_dir = tmp_path / "captures"
    captures_dir.mkdir()
    assets_dir = tmp_path / "assets"
    _create_dummy_png(assets_dir / "eq.png", size=(320, 72))
    _create_dummy_png(assets_dir / "fig.png", size=(480, 320))

    md = (
        "# レポート表と数式\n\n"
        "導入の本文テキストです。\n\n"
        "| 項目 | 値 |\n"
        "| --- | --- |\n"
        "| サンプルA | 123 |\n\n"
        "<table>\n"
        "<thead><tr><th colspan=\"2\">結合表タイトル</th></tr></thead>\n"
        "<tbody>\n"
        "<tr><td rowspan=\"2\">グループ1</td><td>詳細X</td></tr>\n"
        "<tr><td>詳細Y</td></tr>\n"
        "</tbody>\n"
        "</table>\n\n"
        "![数式 (2.1)](assets/eq.png)\n\n"
        "![図解](assets/fig.png)\n\n"
        "![欠損数式](assets/not_found.png)\n"
    )

    for is_vert, fname in ((False, "horiz.pdf"), (True, "vert.pdf")):
        out_pdf = tmp_path / "out" / fname
        res_path = build_markdown_pdf(
            markdown_text=md,
            output_pdf_path=str(out_pdf),
            image_dir=str(captures_dir),
            is_vertical=is_vert,
            include_cover=False,
            title="表画像テスト",
            show_qr_stamp=False,
            enable_traceability=False,
            enable_pdf_protection=False,
        )
        assert Path(res_path).is_file()
        reader = pypdf.PdfReader(res_path)
        assert len(reader.pages) >= 1
        extracted = "\n".join(p.extract_text() or "" for p in reader.pages)
        # 表のセル文字列が PDF に描画されていること（画像パス文字列そのものは印字されない）
        assert "結合表タイトル" in extracted
        assert "詳細X" in extracted
        assert "assets/eq.png" not in extracted
        assert "assets/fig.png" not in extracted


def test_security_steganography_skips_html_table() -> None:
    """encode_zero_width_steganography が HTML <table> ブロック行を壊さず末尾に単一埋め込みすること。"""
    token = generate_traceability_token(custom_label="html_table_tester")
    payload = token["payload"]

    md = (
        "# 第1章 表を含む文書\n\n"
        "表の直前にある本文段落です。\n\n"
        "<table>\n"
        "<thead><tr><th colspan=\"2\">ヘッダ</th></tr></thead>\n"
        "<tbody>\n"
        "<tr><td>セルA</td><td>セルB</td></tr>\n"
        "</tbody>\n"
        "</table>\n\n"
        "<table><tr><td>単一行テーブルセル</td></tr></table>"
    )

    signed = encode_zero_width_steganography(md, payload)
    for line in signed.splitlines():
        if any(tag in line for tag in ("<table>", "<thead>", "<tbody>", "<tr>", "</table>")):
            assert _ZW_0 not in line
            assert _ZW_1 not in line
            assert _ZW_SEP not in line

    decoded = decode_zero_width_steganography(signed)
    assert decoded is not None
    assert token["doc_id"] in decoded
    assert "LABEL:html_table_tester" in decoded


def test_strip_markdown_to_plain_text_expands_html_table() -> None:
    """strip_markdown_to_plain_text が HTML <table> を生タグなしで読みやすいテキストへ展開すること。"""
    md = (
        "# 見出し\n\n"
        "<table>\n"
        "<thead><tr><th colspan=\"2\">売上サマリ</th></tr></thead>\n"
        "<tbody>\n"
        "<tr><td>第1四半期<br/>実績</td><td>100万円</td></tr>\n"
        "<tr><td>第2四半期</td><td>120万円</td></tr>\n"
        "</tbody>\n"
        "</table>\n\n"
        "![数式](assets/eq.png)\n"
        "末尾の**本文**です。\n"
    )

    plain = strip_markdown_to_plain_text(md)
    assert "<table" not in plain
    assert "</td>" not in plain
    assert "<br" not in plain
    assert "売上サマリ" in plain
    assert "第1四半期 実績 | 100万円" in plain
    assert "第2四半期 | 120万円" in plain
    assert "末尾の本文です。" in plain
    assert "assets/eq.png" not in plain
