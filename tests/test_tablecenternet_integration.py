"""ndlocr-lite v2.0.0 TableCenterNet 連携の単体テスト"""
import json
from pathlib import Path

from kkocr.markdown_builder import _apply_tablecenternet_results
from kkocr.md_layout_utils import StructuredLine


def _make_line(order: int, text: str, x: int, y: int, w: int, h: int) -> StructuredLine:
    return StructuredLine(
        page_idx=1,
        order=order,
        text=text,
        line_type="本文",
        x=x,
        y=y,
        width=w,
        height=h,
        is_vertical=False,
        conf=0.95,
    )


def test_apply_tablecenternet_simple_table_prefers_gfm(tmp_path: Path):
    """セル結合がない表は GFM パイプ記法を優先し、領域内の重複行を置換すること"""
    xml_path = tmp_path / "page_0001.xml"
    tables_path = tmp_path / "page_0001.tables.json"
    xml_path.write_text("<OCRDATASET/>", encoding="utf-8")
    tables_path.write_text(
        json.dumps(
            {
                "tables": [
                    {
                        "table_index": 1,
                        "layout_bbox": [100, 100, 500, 300],
                        "has_span": False,
                        "num_cells": 4,
                        "markdown": "| 列A | 列B |\n| --- | --- |\n| 1 | 2 |",
                        "html": "<table><tbody><tr><td>列A</td><td>列B</td></tr></tbody></table>",
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    lines = [
        _make_line(0, "本文の前", 50, 20, 200, 30),
        _make_line(1, "列A", 120, 120, 80, 30),
        _make_line(2, "列B", 300, 120, 80, 30),
        _make_line(3, "本文の後", 50, 350, 200, 30),
    ]

    result = _apply_tablecenternet_results(lines, str(xml_path))
    assert len(result) == 3
    assert result[0].text == "本文の前"
    assert result[1].table_markdown == "| 列A | 列B |\n| --- | --- |\n| 1 | 2 |"
    assert result[2].text == "本文の後"


def test_apply_tablecenternet_spanned_table_prefers_html(tmp_path: Path):
    """セル結合（rowspan/colspan）がある表は HTML <table> へフォールバックすること"""
    xml_path = tmp_path / "page_0002.xml"
    tables_path = tmp_path / "page_0002.tables.json"
    xml_path.write_text("<OCRDATASET/>", encoding="utf-8")
    html_table = '<table class="tablecenternet"><tbody><tr><td colspan="2">見出し</td></tr></tbody></table>'
    tables_path.write_text(
        json.dumps(
            {
                "tables": [
                    {
                        "table_index": 1,
                        "layout_bbox": [100, 100, 500, 300],
                        "has_span": True,
                        "num_cells": 3,
                        "markdown": "| 見出し | 見出し |\n| --- | --- |",
                        "html": html_table,
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    lines = [
        _make_line(1, "見出し", 150, 120, 200, 30),
    ]

    result = _apply_tablecenternet_results(lines, str(xml_path))
    assert len(result) == 1
    assert result[0].table_markdown == html_table


def test_apply_tablecenternet_skips_missing_or_error(tmp_path: Path):
    """tables.json が無い場合や error を含む場合は元の行を保持すること"""
    xml_path = tmp_path / "page_0003.xml"
    xml_path.write_text("<OCRDATASET/>", encoding="utf-8")
    lines = [_make_line(1, "そのまま", 120, 120, 100, 30)]

    assert _apply_tablecenternet_results(lines, str(xml_path)) == lines

    tables_path = tmp_path / "page_0003.tables.json"
    tables_path.write_text(
        json.dumps(
            {
                "tables": [
                    {
                        "table_index": 1,
                        "layout_bbox": [100, 100, 500, 300],
                        "has_span": False,
                        "num_cells": 0,
                        "error": "inference failed",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    assert _apply_tablecenternet_results(lines, str(xml_path)) == lines


def test_embed_figure_regions_into_tablecenternet_html_table():
    """TableCenterNet 出力の HTML <table> 内にある抽出図版が各セルへ <img> 埋め込みされ、表外重複が消えること"""
    import xml.etree.ElementTree as ET
    from kkocr.markdown_builder import _embed_figure_regions_into_html_tables
    from kkocr.region_extractor import ExtractedVisualRegion

    table_html = (
        '<table class="tablecenternet"><tbody>'
        "<tr><td>区分け</td><td>特徴<br>説明</td></tr>"
        "<tr><td>GPC cluster</td><td>房状の球菌<br>例</td></tr>"
        "<tr><td>GPC chain</td><td>連鎖状の球菌</td></tr>"
        "<tr><td>GNR</td><td>棒状の桿菌</td></tr>"
        "</tbody></table>"
    )
    table_line = StructuredLine(
        page_idx=1,
        order=0,
        text="",
        line_type="表組",
        x=100,
        y=100,
        width=400,
        height=400,
        is_vertical=False,
        table_markdown=table_html,
    )
    figs = [
        ExtractedVisualRegion(page_idx=1, x=120, y=220, width=60, height=60, kind="figure", image_path="assets/fig1.png"),
        ExtractedVisualRegion(page_idx=1, x=120, y=320, width=60, height=60, kind="figure", image_path="assets/fig2.png"),
        ExtractedVisualRegion(page_idx=1, x=120, y=420, width=60, height=60, kind="figure", image_path="assets/fig3.png"),
        # 表の外にある通常図版はそのまま残ること
        ExtractedVisualRegion(page_idx=1, x=120, y=560, width=80, height=80, kind="figure", image_path="assets/outside.png"),
    ]

    remaining = _embed_figure_regions_into_html_tables([table_line], figs)
    assert len(remaining) == 1
    assert remaining[0].image_path == "assets/outside.png"

    root = ET.fromstring(table_line.table_markdown)
    trs = root.findall(".//tr")
    assert trs[1].findall("td")[0].find("img").attrib["src"] == "assets/fig1.png"
    assert trs[2].findall("td")[0].find("img").attrib["src"] == "assets/fig2.png"
    assert trs[3].findall("td")[0].find("img").attrib["src"] == "assets/fig3.png"
    assert trs[1].findall("td")[1].find("img") is None


def test_apply_tablecenternet_skips_empty_or_severely_truncated_table(tmp_path: Path):
    """中身が空または元テキストの大半を失った TableCenterNet 結果はスキップし、元行を保持すること"""
    xml_path = tmp_path / "page_0004.xml"
    tables_path = tmp_path / "page_0004.tables.json"
    xml_path.write_text("<OCRDATASET/>", encoding="utf-8")
    tables_path.write_text(
        json.dumps(
            {
                "tables": [
                    {
                        "table_index": 2,
                        "layout_bbox": [96, 430, 595, 575],
                        "has_span": False,
                        "num_cells": 1,
                        "markdown": "|  |  |  |  |\n| --- | --- | --- | --- |",
                        "html": '<table class="tablecenternet"><tbody><tr><td></td><td></td><td></td><td></td></tr></tbody></table>',
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    lines = [
        _make_line(0, "国・地域名", 146, 434, 69, 17),
        _make_line(1, "パキスタン", 147, 458, 68, 16),
        _make_line(2, "17.8", 309, 457, 34, 17),
        _make_line(3, "リビア", 147, 481, 43, 17),
    ]

    result = _apply_tablecenternet_results(lines, str(xml_path))
    assert result == lines
