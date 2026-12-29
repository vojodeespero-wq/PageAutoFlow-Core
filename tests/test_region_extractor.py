"""
PageAutoFlow - 非テキスト領域の逆算抽出・QRデコード・Markdown/EPUB埋め込みのテスト
"""
from pathlib import Path
import zipfile
from PIL import Image, ImageDraw
import qrcode

from kkocr.epub_builder import build_epub
from kkocr.markdown_builder import build_structured_markdown
from kkocr.region_extractor import extract_non_text_regions_from_page


def _make_qr_pil(url: str, size: int = 160) -> Image.Image:
    qr = qrcode.QRCode(box_size=4, border=2)
    qr.add_data(url)
    qr.make(fit=True)
    return qr.make_image(fill_color="black", back_color="white").convert("RGB").resize(
        (size, size), Image.Resampling.NEAREST
    )


def test_extract_non_text_regions_figure_and_qr(tmp_path: Path):
    """
    <TEXTBLOCK>/<LINE> をマスクして残った領域から写真・図解とQRコードを切り出し、
    QRコードをデコードできること。
    """
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    assets_dir = tmp_path / "assets"
    img_dir.mkdir()
    ocr_dir.mkdir()

    # 白紙 800x1000 を作成
    page_img = Image.new("RGB", (800, 1000), color=(255, 255, 255))
    draw = ImageDraw.Draw(page_img)

    # 1. OCR が認識するテキスト領域相当（黒帯のダミーテキスト模様）
    draw.rectangle([60, 80, 500, 120], fill=(30, 30, 30))
    draw.rectangle([60, 150, 520, 210], fill=(40, 40, 40))

    # 2. 非テキスト領域: 写真・図解 (x=80..380, y=260..460)
    draw.rectangle([80, 260, 380, 460], fill=(60, 140, 210), outline=(20, 60, 120), width=4)
    draw.ellipse([130, 290, 330, 430], fill=(240, 200, 80))

    # 3. テキスト「もっと詳しく」領域 (y=520..560)
    draw.rectangle([60, 520, 260, 560], fill=(20, 20, 20))

    # 4. 非テキスト領域: QRコード (x=80..240, y=600..760)
    target_url = "https://www.city.kobe.lg.jp/kosodate/"
    qr_img = _make_qr_pil(target_url, size=160)
    page_img.paste(qr_img, (80, 600))

    img_path = str(img_dir / "page_0001.png")
    page_img.save(img_path)

    xml_path = str(ocr_dir / "page_0001.xml")
    Path(xml_path).write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE IMAGENAME="page_0001.png" WIDTH="800" HEIGHT="1000">
  <TEXTBLOCK X="60" Y="80" WIDTH="460" HEIGHT="130">
    <LINE STRING="子育て支援のご案内" TYPE="タイトル本文" X="60" Y="80" WIDTH="440" HEIGHT="40" CONF="0.95" ORDER="1"/>
    <LINE STRING="地域の子育て情報をまとめて確認できます。" TYPE="本文" X="60" Y="150" WIDTH="460" HEIGHT="60" CONF="0.95" ORDER="2"/>
  </TEXTBLOCK>
  <TEXTBLOCK X="60" Y="520" WIDTH="200" HEIGHT="40">
    <LINE STRING="もっと詳しく" TYPE="本文" X="60" Y="520" WIDTH="200" HEIGHT="40" CONF="0.95" ORDER="3"/>
  </TEXTBLOCK>
</PAGE></DOCUMENT>""",
        encoding="utf-8",
    )

    regions = extract_non_text_regions_from_page(
        xml_path=xml_path,
        img_path=img_path,
        page_idx=1,
        assets_dir=str(assets_dir),
    )

    assert len(regions) == 2
    kinds = {r.kind for r in regions}
    assert kinds == {"figure", "qr"}

    qr_reg = next(r for r in regions if r.kind == "qr")
    assert target_url in qr_reg.qr_urls
    assert Path(qr_reg.image_path).is_file()

    fig_reg = next(r for r in regions if r.kind == "figure")
    assert Path(fig_reg.image_path).is_file()


def test_markdown_and_epub_embed_extracted_figures_and_qr_links(tmp_path: Path):
    """
    build_structured_markdown で「もっと詳しく」直下にQR URLリンクが自動付与され、
    リフロー型 EPUB にも切り出し画像とリンクが埋め込まれること。
    """
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    assets_dir = tmp_path / "assets"
    img_dir.mkdir()
    ocr_dir.mkdir()

    page_img = Image.new("RGB", (800, 1000), color=(255, 255, 255))
    draw = ImageDraw.Draw(page_img)
    draw.rectangle([80, 260, 380, 460], fill=(80, 160, 120))
    target_url = "https://www.city.kobe.lg.jp/kosodate/"
    page_img.paste(_make_qr_pil(target_url, size=160), (80, 600))

    page_img.save(str(img_dir / "page_0001.png"))
    (ocr_dir / "page_0001.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE IMAGENAME="page_0001.png" WIDTH="800" HEIGHT="1000">
  <TEXTBLOCK X="60" Y="80" WIDTH="460" HEIGHT="120">
    <LINE STRING="こうべ子育て帳" TYPE="タイトル本文" X="60" Y="80" WIDTH="440" HEIGHT="40" CONF="0.96" ORDER="1"/>
    <LINE STRING="各区の相談窓口や手続きをご案内します。" TYPE="本文" X="60" Y="140" WIDTH="460" HEIGHT="30" CONF="0.95" ORDER="2"/>
  </TEXTBLOCK>
  <TEXTBLOCK X="60" Y="520" WIDTH="200" HEIGHT="40">
    <LINE STRING="もっと詳しく" TYPE="本文" X="60" Y="520" WIDTH="200" HEIGHT="40" CONF="0.95" ORDER="3"/>
  </TEXTBLOCK>
</PAGE></DOCUMENT>""",
        encoding="utf-8",
    )

    md = build_structured_markdown(
        output_dir=str(ocr_dir),
        image_dir=str(img_dir),
        extract_figures=True,
        assets_dir=str(assets_dir),
    )

    assert "![図解](" in md
    assert "![QRコード](" in md
    assert f"[{target_url}]({target_url})" in md

    # 「もっと詳しく」の直後に QR 画像と URL リンクが出現すること
    pos_detail = md.index("もっと詳しく")
    pos_qr_img = md.index("![QRコード](")
    pos_url = md.index(f"[{target_url}]")
    assert pos_detail < pos_qr_img < pos_url

    # リフロー型 EPUB へ変換し、画像バンドルと <a> リンク埋め込みを確認
    out_epub = str(tmp_path / "kobe_kosodate.epub")
    build_epub(
        markdown_text=md,
        output_epub_path=out_epub,
        mode="reflow",
        enable_traceability=False,
    )

    with zipfile.ZipFile(out_epub, "r") as zf:
        names = zf.namelist()
        image_entries = [n for n in names if n.startswith("OEBPS/images/fig_")]
        assert len(image_entries) == 2

        opf_xml = zf.read("OEBPS/content.opf").decode("utf-8")
        assert "images/fig_001.png" in opf_xml
        assert "images/fig_002.png" in opf_xml

        sec_xml = zf.read("OEBPS/sec_001.xhtml").decode("utf-8")
        assert '<img src="images/fig_001.png"' in sec_xml
        assert '<img src="images/fig_002.png"' in sec_xml
        assert f'<a href="{target_url}">{target_url}</a>' in sec_xml


def test_stage1_stage2_no_duplicate_and_block_mask_fix(tmp_path: Path):
    """
    1. XML 明示ブロック (TYPE="数式", "化学式", "図版", "組織図") が _build_text_mask() に消されず
       Stage 1 で優先抽出され、Stage 2 で二重切り出しされないこと（重複ゼロ検証）。
    2. Stage 1 NMS で重なる図版と数式が equation 優先で統合されること。
    3. confirmed_table_rects に含まれる領域は Stage 2 で図版として二重切り出しされないこと。
    4. XML にない残余の図解は Stage 2 で救済抽出されること。
    """
    from kkocr.md_layout_utils import PageImageContext

    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    assets_dir = tmp_path / "assets"
    img_dir.mkdir()
    ocr_dir.mkdir()

    page_img = Image.new("RGB", (900, 1100), color=(255, 255, 255))
    draw = ImageDraw.Draw(page_img)

    # 1. 数式ブロック領域 (x=120..420, y=100..170)
    draw.rectangle([130, 115, 410, 155], fill=(20, 20, 20))
    # 2. 化学式ブロック領域 (x=120..360, y=240..320)
    draw.rectangle([135, 255, 345, 305], fill=(30, 30, 100))
    # 3. 組織図ブロック領域 (x=100..400, y=380..520)
    draw.rectangle([110, 390, 390, 510], fill=(70, 150, 200), outline=(20, 40, 80), width=4)
    # 4. 確定済み表領域 (x=100..450, y=580..720) → confirmed_table_rects でマスクされるべき
    draw.rectangle([100, 580, 450, 720], fill=(230, 240, 250), outline=(40, 40, 40), width=3)
    # 5. XML 未記載の残余図解 (x=520..780, y=780..960) → Stage 2 で救済されるべき
    draw.rectangle([520, 780, 780, 960], fill=(210, 120, 60), outline=(90, 40, 20), width=4)

    img_path = str(img_dir / "page_0001.png")
    page_img.save(img_path)

    xml_path = str(ocr_dir / "page_0001.xml")
    Path(xml_path).write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET><PAGE IMAGENAME="page_0001.png" WIDTH="900" HEIGHT="1100">
  <BLOCK TYPE="数式" X="120" Y="100" WIDTH="300" HEIGHT="70" CONF="0.88"/>
  <BLOCK TYPE="図版" X="118" Y="98" WIDTH="304" HEIGHT="74" CONF="0.92"/>
  <BLOCK TYPE="化学式" X="120" Y="240" WIDTH="240" HEIGHT="80" CONF="0.85"/>
  <BLOCK TYPE="組織図" X="100" Y="380" WIDTH="300" HEIGHT="140" CONF="0.82"/>
</PAGE></OCRDATASET>""",
        encoding="utf-8",
    )

    with PageImageContext(img_path) as ctx:
        regions = extract_non_text_regions_from_page(
            xml_path=xml_path,
            img_path=img_path,
            page_idx=1,
            assets_dir=str(assets_dir),
            page_img_ctx=ctx,
            confirmed_table_rects=[(100.0, 580.0, 450.0, 720.0)],
        )

    # 重複ゼロ: equation(1) + chemical(1) + chart(1) + Stage2 figure(1) = 計4件（表は除外、図版と数式の重複はequation優先統合）
    assert len(regions) == 4
    kinds = [r.kind for r in regions]
    assert kinds == ["equation", "chemical", "chart", "figure"]
    assert all(Path(r.image_path).is_file() for r in regions)
    assert "page_0001_equation_" in regions[0].image_path
    assert "page_0001_chemical_" in regions[1].image_path
    assert "page_0001_chart_" in regions[2].image_path
    assert "page_0001_figure_" in regions[3].image_path
