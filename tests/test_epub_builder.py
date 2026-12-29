"""epub_builder モジュールの特性テスト。"""

import zipfile
from pathlib import Path

from PIL import Image

from kkocr.epub_builder import (
    TocItem,
    _generate_css,
    _markdown_to_xhtml_sections,
    build_epub,
)


def test_markdown_to_xhtml_sections_empty() -> None:
    """空の Markdown は既定の「本文」セクションを返す。"""
    sections, toc_items = _markdown_to_xhtml_sections("")
    assert sections == [("本文", "")]
    assert len(toc_items) == 1
    assert isinstance(toc_items[0], TocItem)
    assert toc_items[0].title == "本文"
    assert toc_items[0].href == "sec_001.xhtml"
    assert toc_items[0].level == 1


def test_markdown_to_xhtml_sections_headings_and_toc_hierarchy() -> None:
    """h1/h2/h3 の見出しと階層目次 TocItem が正しく構築される。"""
    md = (
        "導入テキスト\n\n"
        "# 第1章 **始まり**\n"
        "### h2なしのh3\n"
        "## 節A\n"
        "### 小節1\n"
        "# 第2章\n"
        "本文\n"
    )
    sections, toc_items = _markdown_to_xhtml_sections(md)

    assert len(sections) == 3
    assert sections[0][0] == "はじめに"
    assert sections[1][0] == "第1章 始まり"
    assert sections[2][0] == "第2章"

    # セクション1: はじめに
    assert toc_items[0].title == "はじめに"
    assert toc_items[0].href == "sec_001.xhtml"
    assert toc_items[0].children == []

    # セクション2: 第1章 (h2なしh3 -> sec_toc直下、節A -> 小節1)
    sec2_toc = toc_items[1]
    assert sec2_toc.title == "第1章 始まり"
    assert sec2_toc.href == "sec_002.xhtml"
    assert len(sec2_toc.children) == 2

    orphan_h3 = sec2_toc.children[0]
    assert orphan_h3.title == "h2なしのh3"
    assert orphan_h3.level == 3
    assert orphan_h3.href == "sec_002.xhtml#h3_2"

    h2_toc = sec2_toc.children[1]
    assert h2_toc.title == "節A"
    assert h2_toc.level == 2
    assert h2_toc.href == "sec_002.xhtml#h2_3"
    assert len(h2_toc.children) == 1
    assert h2_toc.children[0].title == "小節1"
    assert h2_toc.children[0].level == 3
    assert h2_toc.children[0].href == "sec_002.xhtml#h3_4"

    # XHTML 内の見出しタグ確認
    assert '<h1 id="h1_1">第1章 <strong>始まり</strong></h1>' in sections[1][1]
    assert '<h2 id="h2_3">節A</h2>' in sections[1][1]
    assert '<h3 id="h3_4">小節1</h3>' in sections[1][1]

    # TocItem の nav.xhtml / toc.ncx 生成確認
    nav_html = sec2_toc.to_nav_html()
    assert "<ol>" in nav_html
    assert 'href="sec_002.xhtml#h3_4"' in nav_html

    ncx_xml, next_order = sec2_toc.to_ncx_xml(1)
    assert 'id="navPoint-1" playOrder="1"' in ncx_xml
    assert next_order == 5


def test_markdown_to_xhtml_sections_blocks_and_inline() -> None:
    """箇条書き・引用・段落改行・ページ区切り・インライン記法を検証する。"""
    md = (
        "# 章\n"
        "1行目\n"
        "2行目 with [リンク](https://example.com) & <tag>\n\n"
        "「セリフ行」\n"
        "**強調行**\n\n"
        "- 項目A\n"
        "- **項目B**\n\n"
        "> 引用1\n"
        ">\n"
        "> 引用2\n\n"
        "---\n"
        "--- ページ 2 ---\n"
    )
    sections, _ = _markdown_to_xhtml_sections(md)
    body = sections[0][1]

    # 段落改行とインライン
    assert (
        '<p>1行目\n<br/>\n2行目 with <a href="https://example.com">リンク</a> &amp; &lt;tag&gt;\n</p>'
        in body
    )
    assert '<p class="no-indent">「セリフ行」\n<br/>\n<strong>強調行</strong>\n</p>' in body

    # 箇条書き
    assert '<ul class="toc-list">\n  <li>項目A</li>\n  <li><strong>項目B</strong></li>\n</ul>' in body

    # 引用ブロック
    assert (
        '<blockquote class="ocr-note">\n'
        '  <p class="no-indent">引用1</p>\n'
        '  <p class="no-indent">引用2</p>\n'
        "</blockquote>"
    ) in body

    # ページ区切り
    assert '<hr class="page-delimiter" data-page="---"/>' in body
    assert '<hr class="page-delimiter" data-page="--- ページ 2 ---"/>' in body


def test_markdown_to_xhtml_sections_images(tmp_path: Path) -> None:
    """存在する画像のみ収集し、非存在画像は無視されることを検証する。"""
    img1 = tmp_path / "a.jpg"
    img2 = tmp_path / "b.bmp"
    img1.write_bytes(b"dummy-jpg")
    img2.write_bytes(b"dummy-bmp")
    missing = tmp_path / "missing.png"

    md = (
        "# 画像章\n"
        f"![キャプション1]({img1})\n"
        f"![]({img2})\n"
        f"![存在しない]({missing})\n"
    )
    collector: list[tuple[str, str]] = []
    sections, _ = _markdown_to_xhtml_sections(md, image_collector=collector)
    body = sections[0][1]

    assert collector == [
        (str(img1), "images/fig_001.jpg"),
        (str(img2), "images/fig_002.png"),
    ]
    assert '<div class="figure-box"><img src="images/fig_001.jpg" alt="キャプション1"/></div>' in body
    assert '<div class="figure-box"><img src="images/fig_002.png" alt="図解"/></div>' in body
    assert "missing.png" not in body


def test_generate_css_vertical_and_horizontal() -> None:
    """縦書き・横書き CSS の出力内容を検証する。"""
    css_v = _generate_css(is_vertical=True)
    assert css_v.startswith('@charset "UTF-8";')
    assert "writing-mode: vertical-rl;" in css_v
    assert "-epub-writing-mode: vertical-rl;" in css_v
    assert "margin-left: 1.8em;" in css_v
    assert ".watermark-corner" in css_v

    css_h = _generate_css(is_vertical=False)
    assert css_h.startswith('@charset "UTF-8";')
    assert "writing-mode: horizontal-tb;" in css_h
    assert "border-left: 2px solid #ccc;" in css_h
    assert "margin-top: 2em;" in css_h
    assert ".watermark-corner" in css_h


def _create_dummy_image(path: Path, size: tuple[int, int] = (120, 160)) -> None:
    """テスト用のダミー PNG 画像を作成する。"""
    img = Image.new("RGB", size, color=(240, 240, 240))
    img.save(path, format="PNG")


def test_build_epub_reflow_structure(tmp_path: Path) -> None:
    """リフロー型 EPUB3 の ZIP 構造・OPF・NAV・本文 XHTML を検証する。"""
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    cover_img = img_dir / "page_0001.png"
    fig_img = tmp_path / "fig.png"
    _create_dummy_image(cover_img)
    _create_dummy_image(fig_img, size=(80, 80))

    md = f"# 第1章\n本文テスト。\n\n![挿絵]({fig_img})\n"
    out_epub = tmp_path / "out" / "reflow.epub"

    result_path = build_epub(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        markdown_text=md,
        output_epub_path=str(out_epub),
        is_vertical=True,
        mode="reflow",
        title="テスト書籍",
        show_qr_stamp=False,
        enable_traceability=False,
    )

    assert Path(result_path).is_file()
    with zipfile.ZipFile(result_path, "r") as zf:
        names = zf.namelist()
        assert names[0] == "mimetype"
        mimetype_info = zf.getinfo("mimetype")
        assert mimetype_info.compress_type == zipfile.ZIP_STORED
        assert zf.read("mimetype") == b"application/epub+zip"

        assert "META-INF/container.xml" in names
        assert "OEBPS/style.css" in names
        assert "OEBPS/content.opf" in names
        assert "OEBPS/nav.xhtml" in names
        assert "OEBPS/toc.ncx" in names
        assert "OEBPS/cover.xhtml" in names
        assert "OEBPS/sec_001.xhtml" in names
        assert "OEBPS/images/cover.png" in names
        assert "OEBPS/images/fig_001.png" in names

        opf = zf.read("OEBPS/content.opf").decode("utf-8")
        assert "<dc:title>テスト書籍</dc:title>" in opf
        assert '<meta property="rendition:layout">reflowable</meta>' in opf
        assert 'page-progression-direction="rtl"' in opf

        nav = zf.read("OEBPS/nav.xhtml").decode("utf-8")
        assert "表紙" in nav
        assert "第1章" in nav

        sec1 = zf.read("OEBPS/sec_001.xhtml").decode("utf-8")
        assert "本文テスト。" in sec1
        assert 'src="images/fig_001.png"' in sec1
        assert "colophon-notice" in sec1


def test_build_epub_fixed_layout_structure(tmp_path: Path) -> None:
    """固定レイアウト型 EPUB3 の構造と透明テキストレイヤー埋め込みを検証する。"""
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    p1 = img_dir / "page_0001.png"
    p2 = img_dir / "page_0002.png"
    _create_dummy_image(p1, size=(200, 300))
    _create_dummy_image(p2, size=(200, 300))

    xml2 = ocr_dir / "page_0002.xml"
    xml2.write_text(
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        "<OCR>\n"
        '  <LINE ORDER="1" STRING="横書き行" X="10" Y="20" WIDTH="100" HEIGHT="18"/>\n'
        '  <LINE ORDER="2" STRING="縦書き行" X="150" Y="30" WIDTH="16" HEIGHT="120"/>\n'
        "</OCR>\n",
        encoding="utf-8",
    )

    out_epub = tmp_path / "out" / "fixed.epub"
    result_path = build_epub(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        markdown_text="--- ページ 2 ---\n# 第2ページ見出し\n",
        output_epub_path=str(out_epub),
        is_vertical=False,
        mode="fixed",
        title="固定レイアウト本",
        show_qr_stamp=False,
        enable_traceability=False,
    )

    assert Path(result_path).is_file()
    with zipfile.ZipFile(result_path, "r") as zf:
        names = zf.namelist()
        assert "OEBPS/page_0001.xhtml" in names
        assert "OEBPS/page_0002.xhtml" in names
        assert "OEBPS/images/cover.png" in names
        assert "OEBPS/images/page_0002.png" in names

        opf = zf.read("OEBPS/content.opf").decode("utf-8")
        assert '<meta property="rendition:layout">pre-paginated</meta>' in opf
        assert 'page-progression-direction="ltr"' in opf

        page2_xhtml = zf.read("OEBPS/page_0002.xhtml").decode("utf-8")
        assert "横書き行" in page2_xhtml
        assert "writing-mode: horizontal-tb;" in page2_xhtml
        assert "縦書き行" in page2_xhtml
        assert "writing-mode: vertical-rl;" in page2_xhtml

        nav = zf.read("OEBPS/nav.xhtml").decode("utf-8")
        assert "表紙" in nav
        assert "p.2:" in nav


def test_build_epub_v2_traceability_metadata_and_watermark(tmp_path: Path) -> None:
    """v2 トレーサビリティの OPF メタデータ・リフロー奥付・末尾単一ゼロ幅文字を検証する。"""
    import uuid
    from kkocr.security import decode_zero_width_steganography

    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    md = "# 第1章\n最初の章の本文です。\n\n# 第2章\n最終章の本文です。\n"
    out_none = tmp_path / "out" / "v2_none.epub"
    build_epub(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        markdown_text=md,
        output_epub_path=str(out_none),
        is_vertical=True,
        mode="reflow",
        title="v2検証本",
        author="DummyUser",
        show_qr_stamp=False,
        enable_traceability=True,
        custom_label="読書メモ",
        text_watermark_mode="none",
    )

    with zipfile.ZipFile(out_none, "r") as zf:
        opf = zf.read("OEBPS/content.opf").decode("utf-8")
        assert "<dc:creator>PageAutoFlow</dc:creator>" in opf
        assert "DummyUser" not in opf
        assert "<dc:rights>Personal Use Only | [PAF-v2]|DOC:" in opf
        assert "|LABEL:読書メモ|TAG:" in opf

        # <dc:identifier> が UUID v4 形式であること
        pub_id = opf.split('<dc:identifier id="pub-id">urn:uuid:', 1)[1].split("</dc:identifier>", 1)[0]
        parsed_uuid = uuid.UUID(pub_id)
        assert parsed_uuid.version == 4

        sec1 = zf.read("OEBPS/sec_001.xhtml").decode("utf-8")
        sec2 = zf.read("OEBPS/sec_002.xhtml").decode("utf-8")
        assert decode_zero_width_steganography(sec1) is None
        assert decode_zero_width_steganography(sec2) is None
        assert "DOC:" in sec2
        assert "作成日時:" in sec2
        assert "LABEL: 読書メモ" in sec2
        assert "発行識別子" not in sec2
        assert "DEV-" not in sec2
        assert "SIG" not in sec2

    # text_watermark_mode="tail" 時は最終セクションのみに単一埋め込みされること
    out_tail = tmp_path / "out" / "v2_tail.epub"
    build_epub(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        markdown_text=md,
        output_epub_path=str(out_tail),
        is_vertical=True,
        mode="reflow",
        title="v2検証本(tail)",
        show_qr_stamp=False,
        enable_traceability=True,
        custom_label="読書メモ",
        text_watermark_mode="tail",
    )
    with zipfile.ZipFile(out_tail, "r") as zf:
        sec1_tail = zf.read("OEBPS/sec_001.xhtml").decode("utf-8")
        sec2_tail = zf.read("OEBPS/sec_002.xhtml").decode("utf-8")
        assert decode_zero_width_steganography(sec1_tail) is None
        decoded = decode_zero_width_steganography(sec2_tail)
        assert decoded is not None
        assert "[PAF-v2]" in decoded
        assert "LABEL:読書メモ" in decoded
