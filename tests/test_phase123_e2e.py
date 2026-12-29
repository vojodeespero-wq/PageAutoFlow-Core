"""
Phase 1〜3 結線・統合 E2E テストスイート。

3段組（段抜き見出し＋3段組）＋結合セルあり有線表（合成画像）＋数式ブロック（二重検出 <LINE> あり）
を含むページから build_structured_markdown() → EPUB Reflow / Fixed → Markdown 組版 PDF →
プレーンテキスト変換 → 電子透かし往復復号までを一気通貫で検証する。
"""
from __future__ import annotations

import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Sequence, Tuple
from unittest.mock import patch

import cv2
import numpy as np
from PIL import Image

from kkocr.epub_builder import build_epub
from kkocr.markdown_builder import build_structured_markdown, parse_page_xml_and_image
from kkocr.markdown_pdf_builder import build_markdown_pdf
from kkocr.ocr_engine import strip_markdown_to_plain_text
from kkocr.security import (
    decode_zero_width_steganography,
    encode_zero_width_steganography,
    generate_traceability_token,
)


def _draw_grid_lines(
    img: np.ndarray,
    xs: Sequence[int],
    ys: Sequence[int],
    color: Tuple[int, int, int] = (0, 0, 0),
    thickness: int = 2,
    skip_v_segments: Sequence[Tuple[int, int]] = (),
    skip_h_segments: Sequence[Tuple[int, int]] = (),
) -> None:
    """指定した X/Y グリッド線を合成画像へ描画する。"""
    skip_v = set(skip_v_segments)
    skip_h = set(skip_h_segments)
    num_rows = len(ys) - 1
    num_cols = len(xs) - 1

    for r in range(num_rows):
        for c_line in range(len(xs)):
            if (r, c_line) in skip_v:
                continue
            cv2.line(img, (xs[c_line], ys[r]), (xs[c_line], ys[r + 1]), color, thickness)

    for r_line in range(len(ys)):
        for c in range(num_cols):
            if (r_line, c) in skip_h:
                continue
            cv2.line(img, (xs[c], ys[r_line]), (xs[c + 1], ys[r_line]), color, thickness)


def _create_phase123_fixture(tmp_path: Path) -> Tuple[Path, Path, Path]:
    """
    段抜き見出し＋3段組＋数式ブロック（二重検出ゴミ行あり）＋結合セル有線表を含む
    合成ページ画像と OCR XML を生成して (ocr_dir, img_dir, assets_dir) を返す。
    """
    ocr_dir = tmp_path / "ocr"
    img_dir = tmp_path / "captures"
    assets_dir = tmp_path / "assets"
    ocr_dir.mkdir(parents=True, exist_ok=True)
    img_dir.mkdir(parents=True, exist_ok=True)

    page_w, page_h = 1600, 1200
    canvas = np.full((page_h, page_w, 3), 255, dtype=np.uint8)

    # 数式ブロック領域 (x=600..950, y=350..460) に数式風の前景ストロークを描画
    cv2.putText(
        canvas,
        "E = mc^2",
        (635, 420),
        cv2.FONT_HERSHEY_SIMPLEX,
        1.5,
        (0, 0, 0),
        3,
        cv2.LINE_AA,
    )

    # 結合セルあり有線表 (x=160..1440, y=650..950) を描画
    # 行 0 の列 1-2 間垂直壁を欠損 → "2025年度" が colspan=2
    # 列 0 の行 0-1 間水平壁を欠損 → "区分" が rowspan=2
    xs = [160, 560, 1000, 1440]
    ys = [650, 725, 800, 875, 950]
    _draw_grid_lines(
        canvas,
        xs,
        ys,
        color=(0, 0, 0),
        thickness=2,
        skip_v_segments=[(0, 2)],
        skip_h_segments=[(1, 0)],
    )

    img_path = img_dir / "page_0001.png"
    Image.fromarray(cv2.cvtColor(canvas, cv2.COLOR_BGR2RGB)).save(str(img_path))

    # XML: 3段組はわざと行単位の水平スキャン順 ORDER にして、H-XYCut++ の読み順復元を検証する
    xml_content = f"""<?xml version="1.0" encoding="UTF-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="{page_w}" HEIGHT="{page_h}">
    <!-- 段抜き大見出し -->
    <TEXTBLOCK CONF="0.98">
      <LINE TYPE="タイトル本文" X="100" Y="50" WIDTH="1400" HEIGHT="42" CONF="0.98" ORDER="0" STRING="第1章 総合レイアウト解析の検証" />
    </TEXTBLOCK>

    <!-- 3段組（ORDER はわざと左→中→右の水平スキャン順） -->
    <LINE TYPE="本文" X="80" Y="150" WIDTH="380" HEIGHT="22" CONF="0.95" ORDER="1" STRING="左段の最初の段落です。" />
    <LINE TYPE="本文" X="580" Y="150" WIDTH="380" HEIGHT="22" CONF="0.95" ORDER="2" STRING="中段の最初の段落です。" />
    <LINE TYPE="本文" X="1080" Y="150" WIDTH="380" HEIGHT="22" CONF="0.95" ORDER="3" STRING="右段の最初の段落です。" />

    <LINE TYPE="本文" X="80" Y="184" WIDTH="380" HEIGHT="22" CONF="0.95" ORDER="4" STRING="左段の二行目の文章が続きます。" />
    <LINE TYPE="本文" X="580" Y="184" WIDTH="380" HEIGHT="22" CONF="0.95" ORDER="5" STRING="中段の二行目の文章が続きます。" />
    <LINE TYPE="本文" X="1080" Y="184" WIDTH="380" HEIGHT="22" CONF="0.95" ORDER="6" STRING="右段の二行目の文章が続きます。" />

    <LINE TYPE="本文" X="80" Y="218" WIDTH="380" HEIGHT="22" CONF="0.95" ORDER="7" STRING="左段の三行目で左段が終わります。" />
    <LINE TYPE="本文" X="580" Y="218" WIDTH="380" HEIGHT="22" CONF="0.95" ORDER="8" STRING="中段の三行目で中段が終わります。" />
    <LINE TYPE="本文" X="1080" Y="218" WIDTH="380" HEIGHT="22" CONF="0.95" ORDER="9" STRING="右段の三行目で右段が終わります。" />

    <!-- 数式ブロック＋二重検出された低信頼ゴミ <LINE> -->
    <BLOCK TYPE="数式" X="600" Y="350" WIDTH="350" HEIGHT="110" CONF="0.92" />
    <LINE TYPE="本文" X="620" Y="385" WIDTH="300" HEIGHT="28" CONF="0.42" ORDER="10" STRING="GARBAGE_EQ_OCR_NOISE" />

    <!-- 結合セルあり有線表 (<BLOCK TYPE="表組"> + 各セルの <LINE>) -->
    <BLOCK TYPE="表組" X="155" Y="645" WIDTH="1290" HEIGHT="310" CONF="0.95" />
    <LINE TYPE="本文" X="300" Y="715" WIDTH="80" HEIGHT="22" CONF="0.95" ORDER="11" STRING="区分" />
    <LINE TYPE="本文" X="930" Y="675" WIDTH="140" HEIGHT="22" CONF="0.95" ORDER="12" STRING="2025年度" />
    <LINE TYPE="本文" X="740" Y="750" WIDTH="80" HEIGHT="22" CONF="0.95" ORDER="13" STRING="売上" />
    <LINE TYPE="本文" X="1180" Y="750" WIDTH="80" HEIGHT="22" CONF="0.95" ORDER="14" STRING="利益" />
    <LINE TYPE="本文" X="300" Y="825" WIDTH="100" HEIGHT="22" CONF="0.95" ORDER="15" STRING="東日本" />
    <LINE TYPE="本文" X="745" Y="825" WIDTH="70" HEIGHT="22" CONF="0.95" ORDER="16" STRING="500" />
    <LINE TYPE="本文" X="1185" Y="825" WIDTH="70" HEIGHT="22" CONF="0.95" ORDER="17" STRING="120" />
    <LINE TYPE="本文" X="300" Y="900" WIDTH="100" HEIGHT="22" CONF="0.95" ORDER="18" STRING="西日本" />
    <LINE TYPE="本文" X="745" Y="900" WIDTH="70" HEIGHT="22" CONF="0.95" ORDER="19" STRING="420" />
    <LINE TYPE="本文" X="1185" Y="900" WIDTH="70" HEIGHT="22" CONF="0.95" ORDER="20" STRING="95" />

    <!-- 表下の締め段落 -->
    <LINE TYPE="本文" X="160" Y="1040" WIDTH="1280" HEIGHT="22" CONF="0.96" ORDER="21" STRING="以上の結果から全フェーズの統合動作が確認できた。" />
  </PAGE>
</OCRDATASET>
"""
    xml_path = ocr_dir / "page_0001.xml"
    xml_path.write_text(xml_content, encoding="utf-8")
    return ocr_dir, img_dir, assets_dir


def test_phase123_full_pipeline_e2e(tmp_path: Path) -> None:
    """
    Phase 1〜3 を結線した一気通貫 E2E 検証:
    1. 3段組読み順復元・数式画像埋め込み（ゴミ行抑止）
    2. 結合セル有線表の HTML <table> 出力と図版二重切り出し抑止
    3. EPUB Reflow 生成（XHTML 整形式・<table>・.equation-box）
    4. Markdown 組版 PDF 生成
    5. strip_markdown_to_plain_text() による生 HTML タグ除去・テキスト展開
    6. 電子透かしの HTML <table> 保護と往復復号
    """
    ocr_dir, img_dir, assets_dir = _create_phase123_fixture(tmp_path)

    md_text = build_structured_markdown(
        output_dir=str(ocr_dir),
        image_dir=str(img_dir),
        extract_figures=True,
        assets_dir=str(assets_dir),
    )

    # 1. 読み順検証: 段抜き見出し → 左段 → 中段 → 右段 → 締め段落
    pos_heading = md_text.find("第1章 総合レイアウト解析の検証")
    pos_left1 = md_text.find("左段の最初の段落です。")
    pos_left3 = md_text.find("左段の三行目で左段が終わります。")
    pos_mid1 = md_text.find("中段の最初の段落です。")
    pos_mid3 = md_text.find("中段の三行目で中段が終わります。")
    pos_right1 = md_text.find("右段の最初の段落です。")
    pos_right3 = md_text.find("右段の三行目で右段が終わります。")
    pos_tail = md_text.find("以上の結果から全フェーズの統合動作が確認できた。")

    assert all(
        p >= 0
        for p in (
            pos_heading,
            pos_left1,
            pos_left3,
            pos_mid1,
            pos_mid3,
            pos_right1,
            pos_right3,
            pos_tail,
        )
    ), f"期待される本文が見つかりません:\n{md_text}"
    assert pos_heading < pos_left1 < pos_left3 < pos_mid1 < pos_mid3 < pos_right1 < pos_right3 < pos_tail

    # 1b. 数式ブロックは画像埋め込みされ、二重検出ゴミ行は文字化け出力されないこと
    assert "![数式]" in md_text
    assert "GARBAGE_EQ_OCR_NOISE" not in md_text

    # 2. 結合セル有線表が HTML <table> (colspan/rowspan 付き) として出力され、図版二重切り出しされないこと
    assert "<table>" in md_text
    assert 'colspan="2"' in md_text
    assert 'rowspan="2"' in md_text
    assert "2025年度" in md_text
    assert "東日本" in md_text
    assert "500" in md_text

    asset_files = sorted(p.name for p in assets_dir.glob("*.png"))
    assert any("_equation_" in name for name in asset_files), f"数式画像が生成されていません: {asset_files}"
    assert not any("_figure_" in name for name in asset_files), f"有線表が図版として二重切り出しされました: {asset_files}"

    # 3. EPUB Reflow 生成と XHTML 整形式・<table>・.equation-box の検証
    epub_path = tmp_path / "phase123_reflow.epub"
    built_epub = build_epub(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        markdown_text=md_text,
        output_epub_path=str(epub_path),
        is_vertical=False,
        mode="reflow",
        show_qr_stamp=False,
        enable_traceability=True,
    )
    assert Path(built_epub).is_file()

    found_table = False
    found_equation_box = False
    with zipfile.ZipFile(built_epub, "r") as zf:
        section_names = [
            name
            for name in zf.namelist()
            if name.startswith("OEBPS/sec_") and name.endswith(".xhtml")
        ]
        assert section_names, "EPUB 内にセクション XHTML がありません"
        for name in section_names:
            xhtml_text = zf.read(name).decode("utf-8")
            # XML 整形式パース検証
            ET.fromstring(xhtml_text)
            if "<table" in xhtml_text and 'colspan="2"' in xhtml_text and 'rowspan="2"' in xhtml_text:
                found_table = True
            if 'class="equation-box"' in xhtml_text:
                found_equation_box = True

    assert found_table, "EPUB Reflow XHTML に結合セル <table> が含まれていません"
    assert found_equation_box, "EPUB Reflow XHTML に .equation-box が含まれていません"

    # 4. Markdown 組版 PDF 生成検証
    pdf_path = tmp_path / "phase123_rendered.pdf"
    built_pdf = build_markdown_pdf(
        markdown_text=md_text,
        output_pdf_path=str(pdf_path),
        image_dir=None,
        is_vertical=False,
        include_cover=False,
        show_qr_stamp=False,
        enable_traceability=True,
        enable_pdf_protection=False,
    )
    pdf_bytes = Path(built_pdf).read_bytes()
    assert pdf_bytes.startswith(b"%PDF-")
    assert len(pdf_bytes) > 1024

    # 5. strip_markdown_to_plain_text() で生 HTML タグが残らずテキスト展開されること
    plain_text = strip_markdown_to_plain_text(md_text)
    for raw_tag in ("<table", "</table>", "<thead>", "<tbody>", "<tr>", "<th", "<td"):
        assert raw_tag not in plain_text, f"生 HTML タグ {raw_tag} が残存しています:\n{plain_text}"
    for expected_cell in ("区分", "2025年度", "売上", "利益", "東日本", "500", "西日本", "95"):
        assert expected_cell in plain_text

    # 6. 電子透かしが HTML <table> を壊さず往復復号できること
    secret_token = generate_traceability_token(custom_label="e2e-test")["payload"]
    watermarked = encode_zero_width_steganography(md_text, secret_token)
    assert decode_zero_width_steganography(watermarked) == secret_token

    table_match = re.search(r"<table\b[^>]*>.*?</table>", watermarked, flags=re.DOTALL)
    assert table_match is not None
    table_html = table_match.group(0)
    # HTML <table> 内部へゼロ幅文字が混入していないこと & XML 整形式であること
    assert decode_zero_width_steganography(table_html) is None
    ET.fromstring(table_html)


def test_pass1_skips_visual_table_analysis(tmp_path: Path) -> None:
    """Pass 1 (is_pass1=True) では OpenCV 視覚的表解析が呼ばれないことを確認する。"""
    ocr_dir, img_dir, _ = _create_phase123_fixture(tmp_path)
    xml_path = str(ocr_dir / "page_0001.xml")
    img_path = str(img_dir / "page_0001.png")

    with patch("kkocr.md_table_visual.extract_visual_table_in_roi") as mock_visual:
        lines = parse_page_xml_and_image(
            xml_path, img_path, page_idx=1, doc_ctx=None, is_pass1=True
        )
        assert lines
        mock_visual.assert_not_called()


def test_fixed_epub_suppresses_low_conf_equation_garbage_only(tmp_path: Path) -> None:
    """
    固定レイアウト EPUB の透明テキスト層で、有効な数式ブロック上の低信頼ゴミ行のみを抑止し、
    高信頼単純式は検索性維持のため残すことを確認する。
    """
    ocr_dir = tmp_path / "ocr"
    img_dir = tmp_path / "captures"
    ocr_dir.mkdir(parents=True, exist_ok=True)
    img_dir.mkdir(parents=True, exist_ok=True)

    img = Image.new("RGB", (800, 1000), (255, 255, 255))
    img.save(str(img_dir / "page_0001.png"))

    xml_content = """<?xml version="1.0" encoding="UTF-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="800" HEIGHT="1000">
    <LINE TYPE="本文" X="80" Y="80" WIDTH="500" HEIGHT="26" CONF="0.96" ORDER="0" STRING="通常の本文テキストです。" />
    <BLOCK TYPE="数式" X="120" Y="200" WIDTH="400" HEIGHT="90" CONF="0.93" />
    <LINE TYPE="本文" X="140" Y="225" WIDTH="320" HEIGHT="30" CONF="0.40" ORDER="1" STRING="LOW_CONF_EQ_GARBAGE" />
    <BLOCK TYPE="数式" X="120" Y="360" WIDTH="400" HEIGHT="90" CONF="0.93" />
    <LINE TYPE="本文" X="140" Y="385" WIDTH="200" HEIGHT="30" CONF="0.94" ORDER="2" STRING="E = mc^2" />
  </PAGE>
</OCRDATASET>
"""
    (ocr_dir / "page_0001.xml").write_text(xml_content, encoding="utf-8")

    epub_path = tmp_path / "fixed_eq.epub"
    built = build_epub(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        markdown_text="",
        output_epub_path=str(epub_path),
        is_vertical=False,
        mode="fixed",
        show_qr_stamp=False,
        enable_traceability=False,
    )

    with zipfile.ZipFile(built, "r") as zf:
        page_xhtml = zf.read("OEBPS/page_0001.xhtml").decode("utf-8")

    ET.fromstring(page_xhtml)
    assert "通常の本文テキストです。" in page_xhtml
    assert "LOW_CONF_EQ_GARBAGE" not in page_xhtml
    assert "E = mc^2" in page_xhtml


def test_steganography_table_only_markdown_preserves_parse_any_table_block() -> None:
    """
    HTML <table> のみ（見出し・段落なし）の Markdown へ電子透かしを埋め込んでも、
    </table> へゼロ幅文字が直結せず parse_any_table_block() と往復復号が両方成功すること。
    """
    from kkocr.builders.table_renderer_utils import parse_any_table_block

    table_only_md = (
        "<table>\n"
        "  <thead>\n"
        "    <tr><th>A</th><th>B</th></tr>\n"
        "  </thead>\n"
        "  <tbody>\n"
        "    <tr><td>1</td><td>2</td></tr>\n"
        "  </tbody>\n"
        "</table>"
    )
    secret_token = generate_traceability_token(custom_label="table-only-test")["payload"]
    stego = encode_zero_width_steganography(table_only_md, secret_token)

    assert decode_zero_width_steganography(stego) == secret_token

    parsed_res = parse_any_table_block(stego.splitlines(), 0)
    assert parsed_res is not None
    parsed_table, next_idx = parsed_res
    assert parsed_table.num_rows == 2
    assert parsed_table.num_cols == 2
    assert next_idx <= len(stego.splitlines())

