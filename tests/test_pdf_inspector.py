"""
test_pdf_inspector.py - PDF解析およびレンダリング機能の単体テスト
"""
import os
import tempfile
import pytest
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter

from kkocr.pdf_inspector import inspect_pdf, render_pdf_to_images


@pytest.fixture
def temp_dir():
    with tempfile.TemporaryDirectory() as td:
        yield td


def test_inspect_pdf_no_text_image_only(temp_dir):
    """画像のみ（テキストなし）PDFの判定テスト"""
    # 1. テスト画像作成
    img_path = os.path.join(temp_dir, "test.png")
    img = Image.new("RGB", (200, 200), color=(200, 100, 50))
    img.save(img_path)

    # 2. PDF生成（画像のみ）
    pdf_path = os.path.join(temp_dir, "image_only.pdf")
    c = canvas.Canvas(pdf_path, pagesize=(200, 200))
    c.drawImage(img_path, 0, 0, 200, 200)
    c.showPage()
    c.save()

    # 3. 検査
    result = inspect_pdf(pdf_path)
    assert result.total_pages == 1
    assert result.total_char_count == 0
    assert result.has_images is True
    assert result.pdf_type == "NONE"
    assert result.is_searchable is False
    assert "OCRデータなし" in result.type_label
    assert "(テキストデータは検出されませんでした)" in result.summary_markdown


def test_inspect_pdf_vector_text_only(temp_dir):
    """テキストのみ（画像なし）PDFの判定テスト"""
    pdf_path = os.path.join(temp_dir, "text_only.pdf")
    c = canvas.Canvas(pdf_path, pagesize=letter)
    c.drawString(100, 700, "Hello World! This is a pure electronic vector text PDF.")
    c.showPage()
    c.save()

    result = inspect_pdf(pdf_path)
    assert result.total_pages == 1
    assert result.total_char_count > 10
    assert result.has_images is False
    assert result.pdf_type == "VECTOR_TEXT"
    assert result.is_searchable is True
    assert "Hello World!" in result.summary_markdown


def test_inspect_pdf_searchable(temp_dir):
    """画像＋テキスト（サーチャブルPDF）の判定テスト"""
    img_path = os.path.join(temp_dir, "bg.png")
    img = Image.new("RGB", (300, 300), color=(255, 255, 255))
    img.save(img_path)

    pdf_path = os.path.join(temp_dir, "searchable.pdf")
    c = canvas.Canvas(pdf_path, pagesize=(300, 300))
    c.drawImage(img_path, 0, 0, 300, 300)
    c.drawString(50, 150, "Sample Searchable Text")
    c.showPage()
    c.save()

    result = inspect_pdf(pdf_path)
    assert result.total_pages == 1
    assert result.total_char_count > 5
    assert result.has_images is True
    assert result.pdf_type == "SEARCHABLE"
    assert result.is_searchable is True
    assert "サーチャブルPDF" in result.type_label


def test_render_pdf_to_images(temp_dir):
    """pypdfium2 によるPDFレンダリングテスト"""
    pdf_path = os.path.join(temp_dir, "render_test.pdf")
    c = canvas.Canvas(pdf_path, pagesize=(100, 100))
    c.drawString(10, 50, "Page 1")
    c.showPage()
    c.drawString(10, 50, "Page 2")
    c.showPage()
    c.save()

    out_img_dir = os.path.join(temp_dir, "rendered_imgs")
    images = render_pdf_to_images(pdf_path, out_img_dir, dpi=144)
    assert len(images) == 2
    assert os.path.isfile(images[0])
    assert os.path.isfile(images[1])

    with Image.open(images[0]) as im:
        assert im.size[0] == 200  # 100pt * (144/72) = 200px
        assert im.size[1] == 200
