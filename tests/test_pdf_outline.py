"""
PageAutoFlow - PDF しおり（アウトライン）および論理ページ番号（PageLabels）自動付与のテスト
"""
from pathlib import Path
from PIL import Image
import pypdf

from kkocr.pdf_builder import build_searchable_pdf
from kkocr.pdf_outline import (
    _parse_nombre_text,
    extract_page_nombre_candidates,
    infer_page_labels,
)


def test_parse_nombre_text():
    """多様なノンブル表記のパースと誤爆防止を検証する"""
    assert _parse_nombre_text("12", True) == (12, "/D")
    assert _parse_nombre_text("１２", True) == (12, "/D")
    assert _parse_nombre_text("- 15 -", True) == (15, "/D")
    assert _parse_nombre_text("p.23", True) == (23, "/D")
    assert _parse_nombre_text("（５）", True) == (5, "/D")
    assert _parse_nombre_text("108頁", True) == (108, "/D")
    assert _parse_nombre_text("iv", True) == (4, "/r")
    assert _parse_nombre_text("III", True) == (3, "/R")

    # 非明示タイプでは1文字ローマ数字や4桁年号を除外して誤爆を防ぐ
    assert _parse_nombre_text("I", False) is None
    assert _parse_nombre_text("2025", False) is None
    assert _parse_nombre_text("2025", True) == (2025, "/D")


def test_extract_and_infer_page_labels_with_frontmatter(tmp_path: Path):
    """表紙＋ローマ数字前付け＋本編（欠損あり）から正確な PageLabels が推定されること"""
    ocr_dir = tmp_path / "ocr"
    ocr_dir.mkdir()

    # 1頁: 表紙（ノンブルなし）
    (ocr_dir / "p1.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?><DOCUMENT><PAGE WIDTH="600" HEIGHT="800"></PAGE></DOCUMENT>',
        encoding="utf-8",
    )
    # 2頁: 前付け（ローマ数字 i）
    (ocr_dir / "p2.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE WIDTH="600" HEIGHT="800">
  <BLOCK TYPE="ノンブル" X="280" Y="750" WIDTH="40" HEIGHT="20">
    <LINE STRING="i" TYPE="ノンブル" X="280" Y="750" WIDTH="40" HEIGHT="20" ORDER="1"/>
  </BLOCK>
</PAGE></DOCUMENT>""",
        encoding="utf-8",
    )
    # 3頁: 本編 1ページ目
    (ocr_dir / "p3.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE WIDTH="600" HEIGHT="800">
  <LINE STRING="1" TYPE="ノンブル" X="290" Y="750" WIDTH="20" HEIGHT="20" ORDER="1"/>
</PAGE></DOCUMENT>""",
        encoding="utf-8",
    )
    # 4頁: ノンブル欠損
    (ocr_dir / "p4.xml").write_text(
        '<?xml version="1.0" encoding="utf-8"?><DOCUMENT><PAGE WIDTH="600" HEIGHT="800"></PAGE></DOCUMENT>',
        encoding="utf-8",
    )
    # 5頁: 本編 3ページ目
    (ocr_dir / "p5.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE WIDTH="600" HEIGHT="800">
  <LINE STRING="- 3 -" TYPE="ノンブル" X="280" Y="750" WIDTH="40" HEIGHT="20" ORDER="1"/>
</PAGE></DOCUMENT>""",
        encoding="utf-8",
    )

    cands = {}
    for idx in range(1, 6):
        c = extract_page_nombre_candidates(str(ocr_dir / f"p{idx}.xml"), 600.0, 800.0, idx)
        if c:
            cands[idx] = c

    ranges = infer_page_labels(cands, total_pages=5)
    assert len(ranges) == 3
    assert (ranges[0].start_page, ranges[0].end_page, ranges[0].prefix) == (0, 0, "表紙")
    assert (ranges[1].start_page, ranges[1].end_page, ranges[1].style, ranges[1].start) == (1, 1, "/r", 1)
    assert (ranges[2].start_page, ranges[2].end_page, ranges[2].style, ranges[2].start) == (2, 4, "/D", 1)


def test_extract_page_nombre_fallback_by_coordinates(tmp_path: Path):
    """TYPE="ノンブル" が無くても、ページ端座標の連続数字からオフセット推定できること"""
    ocr_dir = tmp_path / "ocr"
    ocr_dir.mkdir()

    for idx, num in enumerate([45, 46, 47], 1):
        (ocr_dir / f"p{idx}.xml").write_text(
            f"""<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE WIDTH="600" HEIGHT="800">
  <LINE STRING="100" TYPE="本文" X="250" Y="400" WIDTH="50" HEIGHT="20" ORDER="1"/>
  <LINE STRING="{num}" TYPE="本文" X="290" Y="760" WIDTH="20" HEIGHT="16" ORDER="2"/>
</PAGE></DOCUMENT>""",
            encoding="utf-8",
        )

    cands = {
        idx: extract_page_nombre_candidates(str(ocr_dir / f"p{idx}.xml"), 600.0, 800.0, idx)
        for idx in range(1, 4)
    }
    ranges = infer_page_labels(cands, total_pages=3)
    assert len(ranges) == 1
    assert ranges[0].start_page == 0
    assert ranges[0].end_page == 2
    assert ranges[0].style == "/D"
    assert ranges[0].start == 45


def test_build_searchable_pdf_hierarchical_outline_and_page_labels(tmp_path: Path):
    """
    TYPE="タイトル本文" の座標・サイズと TYPE="ノンブル" から、
    階層付きしおり（XYZ座標付き）と論理ページ番号（PageLabels）が暗号化後も保持されること。
    """
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    for i in range(1, 5):
        img = Image.new("RGB", (600, 800), color=(255, 255, 255))
        img.save(str(img_dir / f"page_{i:04d}.png"))

    # 1頁: 表紙
    (ocr_dir / "page_0001.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE IMAGENAME="page_0001.png" WIDTH="600" HEIGHT="800"></PAGE></DOCUMENT>""",
        encoding="utf-8",
    )

    # 2頁: 目次（ローマ数字 i）
    (ocr_dir / "page_0002.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE IMAGENAME="page_0002.png" WIDTH="600" HEIGHT="800">
  <TEXTBLOCK>
    <LINE STRING="目次" TYPE="タイトル本文" X="240" Y="80" WIDTH="120" HEIGHT="40" ORDER="1"/>
    <LINE STRING="第1章 はじめに …… 1" TYPE="本文" X="80" Y="180" WIDTH="400" HEIGHT="20" ORDER="2"/>
    <LINE STRING="第2章 応用編 …… 2" TYPE="本文" X="80" Y="220" WIDTH="400" HEIGHT="20" ORDER="3"/>
  </TEXTBLOCK>
  <BLOCK TYPE="ノンブル" X="280" Y="750" WIDTH="40" HEIGHT="20">
    <LINE STRING="i" TYPE="ノンブル" X="280" Y="750" WIDTH="40" HEIGHT="20" ORDER="4"/>
  </BLOCK>
</PAGE></DOCUMENT>""",
        encoding="utf-8",
    )

    # 3頁: 本編 1ページ目（大見出し 42px + 小見出し 26px + 本文 16px + ノンブル 1）
    (ocr_dir / "page_0003.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE IMAGENAME="page_0003.png" WIDTH="600" HEIGHT="800">
  <TEXTBLOCK>
    <LINE STRING="第1章 はじめに" TYPE="タイトル本文" X="60" Y="100" WIDTH="320" HEIGHT="42" ORDER="1"/>
  </TEXTBLOCK>
  <TEXTBLOCK>
    <LINE STRING="本書の目的" TYPE="タイトル本文" X="60" Y="300" WIDTH="200" HEIGHT="26" ORDER="2"/>
    <LINE STRING="これは本文のテキストです。デジタル化によって検索や引用が簡単になります。" TYPE="本文" X="60" Y="360" WIDTH="460" HEIGHT="16" ORDER="3"/>
    <LINE STRING="この段落では、書籍の電子化における基本的な考え方を詳しく説明しています。" TYPE="本文" X="60" Y="390" WIDTH="460" HEIGHT="16" ORDER="4"/>
    <LINE STRING="さらに、目次の構造化とページ番号の対応付けについても解説を進めていきます。" TYPE="本文" X="60" Y="420" WIDTH="460" HEIGHT="16" ORDER="5"/>
  </TEXTBLOCK>
  <LINE STRING="1" TYPE="ノンブル" X="290" Y="750" WIDTH="20" HEIGHT="18" ORDER="6"/>
</PAGE></DOCUMENT>""",
        encoding="utf-8",
    )

    # 4頁: 本編 2ページ目（大見出し 42px + 本文 + ノンブル 2）
    (ocr_dir / "page_0004.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE IMAGENAME="page_0004.png" WIDTH="600" HEIGHT="800">
  <TEXTBLOCK>
    <LINE STRING="第2章 応用編" TYPE="タイトル本文" X="60" Y="120" WIDTH="300" HEIGHT="42" ORDER="1"/>
    <LINE STRING="実践的な使い方を解説します。ここでは具体的な手順を順番に見ていきましょう。" TYPE="本文" X="60" Y="200" WIDTH="460" HEIGHT="16" ORDER="2"/>
    <LINE STRING="まず最初に、対象となる書籍の解像度や余白設定を確認することが重要です。" TYPE="本文" X="60" Y="230" WIDTH="460" HEIGHT="16" ORDER="3"/>
    <LINE STRING="次に、自動抽出された見出し階層としおりの動作をビューワ上で確かめます。" TYPE="本文" X="60" Y="260" WIDTH="460" HEIGHT="16" ORDER="4"/>
  </TEXTBLOCK>
  <LINE STRING="2" TYPE="ノンブル" X="290" Y="750" WIDTH="20" HEIGHT="18" ORDER="5"/>
</PAGE></DOCUMENT>""",
        encoding="utf-8",
    )

    out_pdf = str(tmp_path / "book_with_outline.pdf")
    build_searchable_pdf(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        output_pdf_path=out_pdf,
        enable_traceability=True,
        enable_pdf_protection=True,
    )

    reader = pypdf.PdfReader(out_pdf)
    assert reader.is_encrypted is True
    assert reader.page_mode == "/UseOutlines"
    assert reader.page_labels == ["表紙", "i", "1", "2"]

    # アウトライン構造の検証: 表紙, 目次, 第1章(子: 本書の目的), 第2章
    outline = reader.outline
    top_titles = [item["/Title"] for item in outline if isinstance(item, dict)]
    assert "表紙" in top_titles, f"outline={outline}"
    assert "目次" in top_titles, f"outline={outline}"
    assert any("第1章" in t for t in top_titles), f"top_titles={top_titles}, outline={outline}"
    assert any("第2章" in t for t in top_titles), f"top_titles={top_titles}, outline={outline}"

    # 第1章の直下に「本書の目的」がネストされていること
    nested_lists = [item for item in outline if isinstance(item, list)]
    assert len(nested_lists) >= 1
    child_titles = [c["/Title"] for c in nested_lists[0] if isinstance(c, dict)]
    assert any("本書の目的" in t for t in child_titles)

    # 見出しの座標（/Top）が画像高さ 800 - Y に変換されていること
    ch1 = next(item for item in outline if isinstance(item, dict) and "第1章" in item["/Title"])
    assert ch1["/Type"] == "/XYZ"
    assert float(ch1["/Top"]) == 700.0  # 800 - 100


def test_build_searchable_pdf_fallback_when_no_headings(tmp_path: Path):
    """見出しもノンブルもない画像のみPDFでも、ページ単位のフォールバックしおりが生成されること"""
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    for i in range(1, 3):
        Image.new("RGB", (400, 600), color=(255, 255, 255)).save(
            str(img_dir / f"page_{i:04d}.png")
        )

    out_pdf = str(tmp_path / "fallback.pdf")
    build_searchable_pdf(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        output_pdf_path=out_pdf,
        enable_traceability=False,
        enable_pdf_protection=False,
    )

    reader = pypdf.PdfReader(out_pdf)
    assert reader.page_labels == ["1", "2"]
    titles = [item["/Title"] for item in reader.outline if isinstance(item, dict)]
    assert titles == ["表紙", "ページ 2"]


def test_searchable_pdf_excludes_garbage_and_running_headers(tmp_path: Path):
    """
    CONFが低い装飾誤読（材材材... / ANOD31VO...）や端の柱・ノンブル・広告文字が
    透明テキスト層から除外され、本文・見出しのみ検索可能テキストとして埋め込まれること。
    かつノンブルは論理ページ番号（PageLabels）として正しく反映されること。
    """
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    for i in range(1, 5):
        Image.new("RGB", (600, 800), color=(255, 255, 255)).save(
            str(img_dir / f"page_{i:04d}.png")
        )

    for i in range(1, 5):
        (ocr_dir / f"page_{i:04d}.xml").write_text(
            f"""<?xml version="1.0" encoding="utf-8"?>
<DOCUMENT><PAGE IMAGENAME="page_{i:04d}.png" WIDTH="600" HEIGHT="800">
  <BLOCK TYPE="柱" X="40" Y="20" WIDTH="200" HEIGHT="18">
    <LINE STRING="第1章 サンプル書籍の柱" TYPE="柱" X="40" Y="20" WIDTH="200" HEIGHT="18" CONF="0.90" ORDER="1"/>
  </BLOCK>
  <TEXTBLOCK>
    <LINE STRING="第{i}節 正しい見出し" TYPE="タイトル本文" X="60" Y="100" WIDTH="260" HEIGHT="32" CONF="0.95" ORDER="2"/>
    <LINE STRING="これは検索されるべき正常な本文です。" TYPE="本文" X="60" Y="180" WIDTH="420" HEIGHT="18" CONF="0.96" ORDER="3"/>
    <LINE STRING="材材材材材材" TYPE="本文" X="100" Y="240" WIDTH="200" HEIGHT="20" CONF="0.45" ORDER="4"/>
    <LINE STRING="ANOD31VO妊娠中" TYPE="本文" X="10" Y="300" WIDTH="30" HEIGHT="180" CONF="0.60" ORDER="5"/>
    <LINE STRING="あいう" TYPE="本文" X="100" Y="400" WIDTH="80" HEIGHT="18" CONF="0.15" ORDER="6"/>
  </TEXTBLOCK>
  <BLOCK TYPE="広告" X="60" Y="620" WIDTH="300" HEIGHT="40">
    <LINE STRING="今すぐ購入キャンペーン" TYPE="広告文字" X="60" Y="620" WIDTH="300" HEIGHT="40" CONF="0.88" ORDER="7"/>
  </BLOCK>
  <BLOCK TYPE="ノンブル" X="280" Y="760" WIDTH="40" HEIGHT="20">
    <LINE STRING="{i + 10}" TYPE="ノンブル" X="280" Y="760" WIDTH="40" HEIGHT="20" CONF="0.92" ORDER="8"/>
  </BLOCK>
</PAGE></DOCUMENT>""",
            encoding="utf-8",
        )

    out_pdf = str(tmp_path / "clean_searchable.pdf")
    build_searchable_pdf(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        output_pdf_path=out_pdf,
        enable_traceability=False,
        enable_pdf_protection=False,
    )

    reader = pypdf.PdfReader(out_pdf)
    # ノンブル 11, 12, 13, 14 は PageLabels として反映されていること
    assert reader.page_labels == ["11", "12", "13", "14"]

    for i, page in enumerate(reader.pages, 1):
        extracted = page.extract_text()
        assert f"第{i}節" in extracted
        assert "正しい見出し" in extracted
        assert "これは検索されるべき正常な本文です。" in extracted
        # ゴミ文字・柱・広告・ノンブルは透明テキスト層に含まれないこと
        assert "材材材" not in extracted
        assert "ANOD31VO" not in extracted
        assert "あいう" not in extracted
        assert "サンプル書籍の柱" not in extracted
        assert "今すぐ購入キャンペーン" not in extracted
        assert str(i + 10) not in extracted


def test_searchable_pdf_v2_metadata_and_first_page_only_token(tmp_path: Path):
    """v2 メタデータが PageAutoFlow 固定であり、透明テキスト層の [PAF-v2] が1頁目のみに埋め込まれること"""
    import os

    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    for i in (1, 2):
        Image.new("RGB", (500, 700), color=(255, 255, 255)).save(
            str(img_dir / f"page_{i:04d}.png")
        )
        (ocr_dir / f"page_{i:04d}.xml").write_text(
            f'<?xml version="1.0" encoding="utf-8"?>'
            f'<DOCUMENT><PAGE IMAGENAME="page_{i:04d}.png" WIDTH="500" HEIGHT="700">'
            f'<LINE STRING="ページ{i}の本文" TYPE="本文" X="60" Y="100" WIDTH="200" HEIGHT="20" ORDER="1" CONF="0.95"/>'
            f'</PAGE></DOCUMENT>',
            encoding="utf-8",
        )

    out_pdf = str(tmp_path / "v2_meta.pdf")
    build_searchable_pdf(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        output_pdf_path=out_pdf,
        show_qr_stamp=False,
        enable_traceability=True,
        enable_pdf_protection=False,
        custom_label="論文メモ",
    )

    reader = pypdf.PdfReader(out_pdf)
    meta = reader.metadata or {}
    assert meta.get("/Author") == "PageAutoFlow"
    assert meta.get("/Creator") == "PageAutoFlow"
    assert meta.get("/Producer") == "PageAutoFlow"
    subj = str(meta.get("/Subject") or "")
    assert "[PAF-v2]" in subj
    assert "LABEL:論文メモ" in subj

    pc_name = os.environ.get("COMPUTERNAME", "")
    if pc_name:
        assert pc_name not in subj

    p1_text = reader.pages[0].extract_text() or ""
    p2_text = reader.pages[1].extract_text() or ""
    assert "[PAF-v2]" in p1_text
    assert "[PAF-v2]" not in p2_text
    assert "Personal Use Only" in p2_text

