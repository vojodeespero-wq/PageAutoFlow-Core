"""
出力ビルダー共通ヘルパー (output_common.py) ユニットテスト
"""
from PIL import Image

from kkocr.output_common import (
    collect_image_files,
    extract_page_titles_from_markdown,
    extract_title_from_markdown,
    find_matching_image,
    find_matching_xml,
    image_to_jpeg_bytes,
)


def test_collect_and_find_matching_image_and_xml(tmp_path):
    img_dir = tmp_path / "imgs"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    Image.new("RGBA", (32, 32), (10, 20, 30, 128)).save(img_dir / "page_0001.png")
    Image.new("RGB", (32, 32), (40, 50, 60)).save(img_dir / "page_0002.jpg")
    (ocr_dir / "page_0001.xml").write_text("<OCRDATASET/>", encoding="utf-8")
    (ocr_dir / "alt.xml").write_text(
        '<OCRDATASET><PAGE IMAGENAME="page_0002.jpg"/></OCRDATASET>', encoding="utf-8"
    )

    files = collect_image_files(str(img_dir))
    assert len(files) == 2
    assert find_matching_image("page_0002", str(img_dir)) == img_dir / "page_0002.jpg"
    assert find_matching_xml(str(img_dir / "page_0001.png"), str(ocr_dir)) == str(
        ocr_dir / "page_0001.xml"
    )
    assert find_matching_xml(str(img_dir / "page_0002.jpg"), str(ocr_dir)) == str(
        ocr_dir / "alt.xml"
    )


def test_image_to_jpeg_bytes_and_markdown_titles():
    rgba = Image.new("RGBA", (20, 20), (255, 0, 0, 128))
    buf = image_to_jpeg_bytes(rgba, quality=80)
    with Image.open(buf) as loaded:
        assert loaded.format == "JPEG"
        assert loaded.mode == "RGB"

    md = "# テスト書籍\n\n--- 1 ページ ---\n## 第一章\n本文\n--- 2 ページ ---\n【話者A】発言"
    assert extract_title_from_markdown(md) == "テスト書籍"
    titles = extract_page_titles_from_markdown(md, total_pages=2)
    assert titles[1] == "テスト書籍"
    assert titles[2] == "話者A"


def test_ensure_cid_fonts_registered_order_independent(monkeypatch):
    """include_vertical_variants の呼び出し順に依存せず横書き/縦書き専用フォントが一貫登録されること"""
    from reportlab.pdfbase import pdfmetrics
    import kkocr.output_common as oc

    for order in [(False, True), (True, False)]:
        monkeypatch.setattr(oc, "_CID_FONTS_REGISTERED", False)
        monkeypatch.setattr(oc, "_VERTICAL_CID_FONTS_REGISTERED", False)
        for flag in order:
            oc.ensure_cid_fonts_registered(include_vertical_variants=flag)

        f_kaku_h = pdfmetrics.getFont("HeiseiKakuGo-W5")
        f_min_h = pdfmetrics.getFont("HeiseiMin-W3")
        f_kaku_v = pdfmetrics.getFont("HeiseiKakuGo-W5-V")
        f_min_v = pdfmetrics.getFont("HeiseiMin-W3-V")

        assert f_kaku_h.isVertical is False
        assert f_min_h.isVertical is False
        assert f_kaku_v.isVertical is True
        assert f_min_v.isVertical is True


def test_pdf_builder_draw_line_text_uses_explicit_vertical_cid_font():
    """pdf_builder._draw_line_text が縦書き行で HeiseiMin-W3-V、横書き行で HeiseiKakuGo-W5 を使うこと"""
    from kkocr.pdf_builder import _draw_line_text, _ensure_cid_fonts_registered

    _ensure_cid_fonts_registered()

    used_fonts = []

    class _DummyTextObj:
        def setFont(self, name, size):
            used_fonts.append(name)

        def setTextRenderMode(self, mode):
            pass

        def setTextOrigin(self, x, y):
            pass

        def setCharSpace(self, val):
            pass

        def setHorizScale(self, val):
            pass

        def textOut(self, text):
            pass

    class _DummyCanvas:
        def saveState(self):
            pass

        def restoreState(self):
            pass

        def setFillColorRGB(self, r, g, b):
            pass

        def beginText(self):
            return _DummyTextObj()

        def drawText(self, text_obj):
            pass

    c = _DummyCanvas()
    # 縦書き（height > width * 1.1）
    _draw_line_text(c, "縦書テスト", x=10, y=10, width=20, height=120, img_height=500)
    # 横書き
    _draw_line_text(c, "横書テスト", x=10, y=10, width=120, height=20, img_height=500)

    assert used_fonts == ["HeiseiMin-W3-V", "HeiseiKakuGo-W5"]
