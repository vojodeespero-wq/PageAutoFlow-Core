"""
Markdown ビルダー (2パス構造化・目次辞書・TEXTBLOCK・ハイブリッド段落結合) 関連テスト
"""
from pathlib import Path

import pytest

import kkocr.md_layout_utils as md_layout_utils
from kkocr.markdown_builder import (
    _deduplicate_heading_text,
    _is_non_heading_noise,
    _split_and_clean_toc_line,
    build_structured_markdown,
    extract_page_headings_map,
    is_cjk_char,
    join_two_text_segments,
)
from kkocr.md_layout_utils import (
    StructuredLine,
    reorder_horizontal_page_lines,
    reorder_horizontal_spread_lines,
)
from kkocr.md_table_utils import _merge_wrapped_rows, detect_and_format_tables_in_page
from kkocr.md_text_utils import detect_list_item, normalize_markdown_output


def test_is_cjk_char():
    # ひらがな・カタカナ・漢字
    assert is_cjk_char("あ") is True
    assert is_cjk_char("ア") is True
    assert is_cjk_char("漢") is True
    assert is_cjk_char("字") is True

    # 英数字・記号
    assert is_cjk_char("A") is False
    assert is_cjk_char("1") is False
    assert is_cjk_char("?") is False
    assert is_cjk_char("") is False


def test_join_two_text_segments_numbers_and_quotes():
    # 行跨ぎで分断された西暦・数値はスペースを入れずに結合する
    assert join_two_text_segments("国際勝共連合は19", "68年に設立された。") == "国際勝共連合は1968年に設立された。"
    assert join_two_text_segments("1", "968年というのは") == "1968年というのは"

    # 行末ノイズで混入した孤立閉じ括弧「」」は除去して結合する
    assert join_two_text_segments("論理的には帰結し」", "ません。") == "論理的には帰結しません。"
    assert join_two_text_segments("過去に日本人がしたこ」", "とを考えたら") == "過去に日本人がしたことを考えたら"

    # 正当なペアのカギ括弧は保持する
    assert (
        join_two_text_segments("日本国民の生活が「根底から覆される」", "ということは")
        == "日本国民の生活が「根底から覆される」ということは"
    )

    # 欧文単語間は半角スペースを補う
    assert join_two_text_segments("connect the", "dots") == "connect the dots"


def test_split_and_clean_toc_line():
    # 書名＋目次＋最初の項目の分離
    assert _split_and_clean_toc_line("常識なき世界を生き延びるために目次 まえがき") == [
        "目次",
        "まえがき",
    ]

    # 点線リーダー＋誤認識ページ番号（……2222等）での分割と除去
    line = '定年設計が揺れた日―想定外とどう向き合うか ……2222専業主婦から"初めてのフルタイム"へ………1222'
    assert _split_and_clean_toc_line(line) == [
        "定年設計が揺れた日―想定外とどう向き合うか",
        '専業主婦から"初めてのフルタイム"へ',
    ]

    # 途中に空白＋ページ番号が挟まった連結目次行の分割
    line2 = "世界一周から一転、「クルマで日本全国へ」そう決めた理由 19歳を重ねてわかった、国内旅行の楽しさ………20"
    assert _split_and_clean_toc_line(line2) == [
        "世界一周から一転、「クルマで日本全国へ」そう決めた理由",
        "歳を重ねてわかった、国内旅行の楽しさ",
    ]

    # 最終項目（おわりに）＋別枠見出し（この本の構成）の分離
    assert _split_and_clean_toc_line("おわりに……55 この本の構成") == [
        "おわりに",
        "この本の構成",
    ]


def test_heading_deduplication_and_noise_filter():
    # 重複した章番号の正規化
    assert (
        _deduplicate_heading_text("第1章 第1章「旅のある暮らし」が私たちの生きがい")
        == "第1章 「旅のある暮らし」が私たちの生きがい"
    )
    assert _deduplicate_heading_text("第1章高市政権とは何か") == "第1章 高市政権とは何か"

    # 非見出しノイズ判定
    assert _is_non_heading_noise("2026年7月") is True
    assert _is_non_heading_noise("↓ひろさん顔!") is True
    assert _is_non_heading_noise("ド」") is True
    assert _is_non_heading_noise("よ。") is True
    assert _is_non_heading_noise("第1章 高市政権とは何か") is False
    assert _is_non_heading_noise("加速主義の影響") is False


def test_two_pass_toc_and_hybrid_paragraph_structuring(tmp_path: Path):
    # Page 1: 目次ページ (書名混入・節リスト・閉じ括弧欠落「「戦後 の風景」・末尾クレジット)
    xml_page1 = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1600" HEIGHT="1000">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="1400" Y="50" WIDTH="32" HEIGHT="500" ORDER="1" STRING="常識なき世界を生き延びるために目次 まえがき"/>
      <LINE TYPE="タイトル本文" X="1300" Y="50" WIDTH="34" HEIGHT="400" ORDER="2" STRING="第1章高市政権とは何か"/>
      <LINE TYPE="本文" X="1220" Y="80" WIDTH="26" HEIGHT="300" ORDER="3" STRING="加速主義の影響"/>
      <LINE TYPE="本文" X="1160" Y="80" WIDTH="26" HEIGHT="300" ORDER="4" STRING="「戦後 の風景"/>
      <LINE TYPE="タイトル本文" X="1080" Y="50" WIDTH="28" HEIGHT="200" ORDER="5" STRING="あとがき"/>
      <LINE TYPE="本文" X="400" Y="600" WIDTH="22" HEIGHT="180" ORDER="6" STRING="カバーデザイン"/>
      <LINE TYPE="本文" X="350" Y="600" WIDTH="22" HEIGHT="180" ORDER="7" STRING="田嶋佳子"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    # Page 2: 本編ページ (見出し照合、文途中の短い行のハイブリッド結合、キャプション分離、ノンブル除外、日付の非見出し化)
    xml_page2 = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0002.png" WIDTH="1600" HEIGHT="1000">
    <BLOCK TYPE="ノンブル" X="50" Y="920" WIDTH="60" HEIGHT="40" CONF="0.90"/>
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="1450" Y="60" WIDTH="36" HEIGHT="450" ORDER="1" STRING="第1章 第1章高市政権とは何か"/>
      <LINE TYPE="本文" X="1360" Y="60" WIDTH="28" HEIGHT="260" ORDER="2" STRING="加速主義の影響"/>
      <LINE TYPE="本文" X="1280" Y="85" WIDTH="26" HEIGHT="500" ORDER="3" STRING="加速主義者たち(イーロン・マスクとかピーター・ティールと"/>
      <LINE TYPE="本文" X="1220" Y="60" WIDTH="26" HEIGHT="820" ORDER="4" STRING="て、資本主義の終焉を早めることです。"/>
      <LINE TYPE="キャプション" X="1150" Y="400" WIDTH="22" HEIGHT="180" ORDER="5" STRING="↓ひろさん顔!"/>
      <LINE TYPE="本文" X="1080" Y="60" WIDTH="28" HEIGHT="260" ORDER="6" STRING="「戦後」の風景"/>
      <LINE TYPE="本文" X="1000" Y="85" WIDTH="26" HEIGHT="820" ORDER="7" STRING="国際勝共連合は19"/>
      <LINE TYPE="本文" X="940" Y="60" WIDTH="26" HEIGHT="820" ORDER="8" STRING="68年に創設された。論理的には帰結し」"/>
      <LINE TYPE="本文" X="880" Y="60" WIDTH="26" HEIGHT="400" ORDER="9" STRING="ません。"/>
      <LINE TYPE="タイトル本文" X="780" Y="500" WIDTH="26" HEIGHT="200" ORDER="10" STRING="2026年7月"/>
      <LINE TYPE="本文" X="60" Y="930" WIDTH="40" HEIGHT="30" ORDER="11" STRING="12"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    (tmp_path / "page_0001.xml").write_text(xml_page1, encoding="utf-8")
    (tmp_path / "page_0002.xml").write_text(xml_page2, encoding="utf-8")

    md = build_structured_markdown(str(tmp_path), image_dir=None)

    # 1. 目次が「## 目次」＋「- まえがき」＋「**第1章 高市政権とは何か**」＋箇条書きに整形されていること
    assert "## 目次" in md
    assert "- まえがき" in md
    assert "**第1章 高市政権とは何か**" in md
    assert "- 加速主義の影響" in md

    # 2. 目次内の閉じ括弧欠落「「戦後 の風景」が本編の「「戦後」の風景」と相互補正されていること
    assert "- 「戦後」の風景" in md
    assert "## 「戦後」の風景" in md

    # 3. 目次末尾のスタッフクレジットが目次リストから切り離され引用注記（> ）になっていること
    assert "> カバーデザイン" in md
    assert "> 田嶋佳子" in md

    # 4. 本編見出しの重複「第1章 第1章...」が正規化され、TYPE="本文" の「加速主義の影響」も目次辞書照合で ## に昇格していること
    assert "# 第1章 高市政権とは何か" in md
    assert "## 加速主義の影響" in md

    # 5. 文途中の短い行が分断されずに1段落に結合されていること
    assert "加速主義者たち(イーロン・マスクとかピーター・ティールとて、資本主義の終焉を早めることです。" in md

    # 6. 行跨ぎ数値（19 + 68年）と孤立閉じ括弧（帰結し」 + ません。）が正規化されていること
    assert "国際勝共連合は1968年に創設された。論理的には帰結しません。" in md

    # 7. キャプション「↓ひろさん顔!」や日付「2026年7月」が見出し（# / ## / ###）に誤昇格していないこと
    assert "### ↓ひろさん顔!" not in md
    assert "> ↓ひろさん顔!" in md
    assert "## 2026年7月" not in md

    # 8. ページ別見出しマップが目次ページと本編章見出しを正しく返すこと
    headings_map = extract_page_headings_map(str(tmp_path), image_dir=None)
    assert headings_map[1] == "目次"
    assert headings_map[2] == "第1章 高市政権とは何か"


def test_magazine_toc_protection_and_false_positive_prevention(tmp_path: Path):
    """
    雑誌・ムック本等で発生する以下の構造解析ケースを検証:
    1. 本物の目次ページ (Page 1) で目次項目が <BLOCK TYPE="広告"> や <LINE TYPE="広告文字">、
       "Contents" が <BLOCK TYPE="柱"> に誤分類されていても、消失せず「目次」として検出・辞書登録されること。
    2. 本編ページ (Page 2) に「..」「...」「--」「10」「●2」等の図解ノイズが多数存在し、
       かつ縦書き大見出しが横スライス崩壊（『極 / 淹一最 / れ杯高 / るをの / 最高 / 意思』）していても、
       本編ページが「目次」と誤判定されず、目次辞書の和文文字集合照合により『最高の一杯を淹れる極意』に修復されること。
    3. 本編ページ (Page 3) で 2行分割見出し（『まずはコーヒーの味を』+『理解しましょう!』）が
       同義語正規化（珈琲⇔コーヒー）＋TEXTBLOCK結合により目次エントリ『まずは珈琲の味を理解しましょう!』と一致すること。
    """
    xml_toc = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1439" HEIGHT="948">
    <BLOCK TYPE="柱" X="850" Y="80" WIDTH="120" HEIGHT="30" CONF="0.90">
      <LINE TYPE="本文" X="855" Y="82" WIDTH="110" HEIGHT="24" ORDER="1" STRING="Contents"/>
    </BLOCK>
    <BLOCK TYPE="広告" X="750" Y="150" WIDTH="600" HEIGHT="700" CONF="0.90">
      <LINE TYPE="タイトル本文" X="800" Y="200" WIDTH="320" HEIGHT="22" ORDER="2" STRING="最高の一杯を淹れる極意……03"/>
      <LINE TYPE="広告文字" X="800" Y="250" WIDTH="360" HEIGHT="16" ORDER="3" STRING="まずは珈琲の味を理解しましょう!--06"/>
      <LINE TYPE="広告文字" X="800" Y="300" WIDTH="420" HEIGHT="16" ORDER="4" STRING="メリタ/アロマフィルター……14 ハリオ/V60……17"/>
    </BLOCK>
  </PAGE>
</OCRDATASET>"""

    xml_body_p2 = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0002.png" WIDTH="1439" HEIGHT="948">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="1180" Y="120" WIDTH="40" HEIGHT="40" ORDER="1" STRING="極"/>
      <LINE TYPE="タイトル本文" X="1160" Y="160" WIDTH="120" HEIGHT="40" ORDER="2" STRING="淹一最"/>
      <LINE TYPE="タイトル本文" X="1160" Y="210" WIDTH="120" HEIGHT="40" ORDER="3" STRING="れ杯高"/>
      <LINE TYPE="タイトル本文" X="1160" Y="260" WIDTH="120" HEIGHT="40" ORDER="4" STRING="るをの"/>
      <LINE TYPE="タイトル本文" X="1220" Y="160" WIDTH="40" HEIGHT="80" ORDER="5" STRING="最高"/>
      <LINE TYPE="タイトル本文" X="1140" Y="310" WIDTH="40" HEIGHT="80" ORDER="6" STRING="意思"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="キャプション" X="200" Y="300" WIDTH="20" HEIGHT="20" ORDER="7" STRING=".."/>
      <LINE TYPE="キャプション" X="300" Y="300" WIDTH="20" HEIGHT="20" ORDER="8" STRING="..."/>
      <LINE TYPE="キャプション" X="400" Y="300" WIDTH="20" HEIGHT="20" ORDER="9" STRING="--"/>
      <LINE TYPE="タイトル本文" X="500" Y="300" WIDTH="25" HEIGHT="25" ORDER="10" STRING="10"/>
      <LINE TYPE="本文" X="200" Y="400" WIDTH="300" HEIGHT="16" ORDER="11" STRING="美味しいコーヒーを淹れるためには豆の鮮度が重要です。"/>
      <LINE TYPE="本文" X="200" Y="430" WIDTH="300" HEIGHT="16" ORDER="12" STRING="お湯の温度や注ぎ方によっても味わいが大きく変化します。"/>
      <LINE TYPE="本文" X="200" Y="460" WIDTH="300" HEIGHT="16" ORDER="13" STRING="まずは基本の道具を揃えて丁寧にドリップしてみましょう。"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    xml_body_p3 = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0003.png" WIDTH="1439" HEIGHT="948">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="850" Y="120" WIDTH="320" HEIGHT="28" ORDER="1" STRING="まずはコーヒーの味を"/>
      <LINE TYPE="タイトル本文" X="850" Y="155" WIDTH="280" HEIGHT="28" ORDER="2" STRING="理解しましょう!"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="100" Y="200" WIDTH="30" HEIGHT="20" ORDER="3" STRING="●2"/>
      <LINE TYPE="キャプション" X="150" Y="250" WIDTH="20" HEIGHT="20" ORDER="4" STRING="....."/>
      <LINE TYPE="本文" X="800" Y="300" WIDTH="350" HEIGHT="15" ORDER="5" STRING="酸味と苦味のバランスを知ることが最初のステップです。"/>
      <LINE TYPE="本文" X="800" Y="330" WIDTH="350" HEIGHT="15" ORDER="6" STRING="焙煎度合いによっても香りやコクの印象が変わります。"/>
      <LINE TYPE="本文" X="800" Y="360" WIDTH="350" HEIGHT="15" ORDER="7" STRING="自分の好みのテイストを見つけることから始めましょう。"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    (tmp_path / "page_0001.xml").write_text(xml_toc, encoding="utf-8")
    (tmp_path / "page_0002.xml").write_text(xml_body_p2, encoding="utf-8")
    (tmp_path / "page_0003.xml").write_text(xml_body_p3, encoding="utf-8")

    headings_map = extract_page_headings_map(str(tmp_path), image_dir=None)
    # Page 1 のみが「目次」となり、Page 2, Page 3 は「目次」に誤判定されないこと
    assert headings_map[1] == "目次"
    assert headings_map[2] == "最高の一杯を淹れる極意"
    assert headings_map[3] == "まずは珈琲の味を理解しましょう!"

    md = build_structured_markdown(str(tmp_path), image_dir=None)
    assert "# 最高の一杯を淹れる極意" in md
    assert "## まずは珈琲の味を理解しましょう!" in md
    assert "- メリタ/アロマフィルター" in md


def test_horizontal_spread_pamphlet_structuring(tmp_path: Path):
    """
    横書き・見開きパンフレット（『こうべ子育て帳』型）における構造化を検証:
    1. 先頭2桁ページ番号＋INDEX形式の目次ページが正しく構造化されること
    2. 端の縦書きカテゴリタブ（ANOD31VO妊娠中）や低信頼度の反復文字ゴミが除外されること
    3. 下部貫通バナーの読み順が左→右に復元され、大サイズ本文（制度名）が見出し化されること
    """
    xml_toc = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1500" HEIGHT="1066">
    <TEXTBLOCK CONF="0.80">
      <LINE TYPE="タイトル本文" X="75" Y="77" WIDTH="95" HEIGHT="32" CONF="0.55" ORDER="1" STRING="毛くじ"/>
      <LINE TYPE="本文" X="177" Y="98" WIDTH="31" HEIGHT="8" CONF="0.48" ORDER="2" STRING="INDEX"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.88">
      <LINE TYPE="本文" X="128" Y="184" WIDTH="367" HEIGHT="22" CONF="0.89" ORDER="3" STRING="03妊娠届を出したら、その次は……"/>
      <LINE TYPE="本文" X="159" Y="224" WIDTH="302" HEIGHT="13" CONF="0.90" ORDER="4" STRING="03妊娠中のからだをチェック妊婦健康診査費用の助成"/>
      <LINE TYPE="本文" X="160" Y="274" WIDTH="349" HEIGHT="13" CONF="0.88" ORDER="5" STRING="04妊娠時と出産時に給付金妊娠・出産・子育て寄り添い支援事業"/>
      <LINE TYPE="本文" X="129" Y="313" WIDTH="483" HEIGHT="23" CONF="0.84" ORDER="6" STRING="05妊娠中の暮らしをサポートしてもらう"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    xml_spread = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0002.png" WIDTH="1500" HEIGHT="1066">
    <TEXTBLOCK CONF="0.30">
      <LINE TYPE="タイトル本文" X="18" Y="66" WIDTH="16" HEIGHT="118" CONF="0.61" ORDER="1" STRING="ANOD31VO妊娠中"/>
      <LINE TYPE="本文" X="88" Y="591" WIDTH="120" HEIGHT="7" CONF="0.38" ORDER="2" STRING="用材材材材材材材材材材"/>
      <LINE TYPE="タイトル本文" X="1350" Y="77" WIDTH="47" HEIGHT="34" CONF="0.39" ORDER="3" STRING="いい"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.90">
      <LINE TYPE="タイトル本文" X="76" Y="112" WIDTH="657" HEIGHT="39" CONF="0.85" ORDER="4" STRING="妊娠届を出したら、その次は……"/>
      <LINE TYPE="本文" X="78" Y="188" WIDTH="160" HEIGHT="22" CONF="0.81" ORDER="5" STRING="妊婦健康診査費用の助成"/>
      <LINE TYPE="本文" X="286" Y="195" WIDTH="410" HEIGHT="13" CONF="0.92" ORDER="6" STRING="妊娠中のからだをチェックしましょう。"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.90">
      <LINE TYPE="本文" X="783" Y="188" WIDTH="215" HEIGHT="22" CONF="0.90" ORDER="7" STRING="寄り添い支援事業"/>
      <LINE TYPE="本文" X="1047" Y="195" WIDTH="294" HEIGHT="13" CONF="0.94" ORDER="8" STRING="妊娠時と出産時に給付金がもらえます。"/>
      <LINE TYPE="本文" X="850" Y="400" WIDTH="180" HEIGHT="13" CONF="0.88" ORDER="9" STRING="妊娠届を出したら"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.70">
      <LINE TYPE="タイトル本文" X="769" Y="945" WIDTH="399" HEIGHT="16" CONF="0.69" ORDER="10" STRING="後、神戸市に申請すると支給されます。"/>
      <LINE TYPE="タイトル本文" X="91" Y="945" WIDTH="644" HEIGHT="16" CONF="0.58" ORDER="11" STRING="兵庫県外で健診を受ける方は、一度自己負担した"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    (tmp_path / "page_0001.xml").write_text(xml_toc, encoding="utf-8")
    (tmp_path / "page_0002.xml").write_text(xml_spread, encoding="utf-8")

    md = build_structured_markdown(str(tmp_path), image_dir=None)
    assert "## 目次" in md
    assert "- 03妊娠中のからだをチェック妊婦健康診査費用の助成" in md
    assert "ANOD31VO" not in md
    assert "用材材材" not in md
    assert "## いい" not in md
    assert "### 妊婦健康診査費用の助成" in md
    assert "### 寄り添い支援事業" in md
    # 図中の短いラベルが長い目次見出しに誤爆しないこと
    assert md.count("妊娠届を出したら、その次は……") == 1
    # 下部貫通バナーが左→右の順に並んでいること
    pos_left = md.index("兵庫県外で健診を受ける方は、一度自己負担した")
    pos_right = md.index("後、神戸市に申請すると支給されます。")
    assert pos_left < pos_right


def test_horizontal_table_detection_and_markdown_formatting(tmp_path: Path):
    """
    横書きページの座標ベースの表（テーブル）検出と GFM Markdown テーブル出力を検証:
    1. 3列×3行の表が | header | ... | + | --- | ... | 形式に変換されること
    2. セル内のパイプ文字 '|' がエスケープされること
    3. 表の前後の見出し・通常段落の順序が保たれること
    """
    xml_table = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1200" HEIGHT="1600">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="80" Y="80" WIDTH="320" HEIGHT="32" ORDER="1" STRING="ドリッパー比較表"/>
      <LINE TYPE="本文" X="80" Y="140" WIDTH="700" HEIGHT="18" ORDER="2" STRING="代表的な製品の特徴は以下の通りです。"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.92">
      <LINE TYPE="本文" X="80" Y="220" WIDTH="140" HEIGHT="18" ORDER="3" STRING="製品名"/>
      <LINE TYPE="本文" X="360" Y="220" WIDTH="100" HEIGHT="18" ORDER="4" STRING="材質"/>
      <LINE TYPE="本文" X="620" Y="220" WIDTH="160" HEIGHT="18" ORDER="5" STRING="特徴"/>

      <LINE TYPE="本文" X="80" Y="260" WIDTH="160" HEIGHT="18" ORDER="6" STRING="V60透過"/>
      <LINE TYPE="本文" X="360" Y="260" WIDTH="100" HEIGHT="18" ORDER="7" STRING="樹脂"/>
      <LINE TYPE="本文" X="620" Y="260" WIDTH="200" HEIGHT="18" ORDER="8" STRING="円すい|高速"/>

      <LINE TYPE="本文" X="80" Y="300" WIDTH="160" HEIGHT="18" ORDER="9" STRING="カリタ102"/>
      <LINE TYPE="本文" X="360" Y="300" WIDTH="100" HEIGHT="18" ORDER="10" STRING="陶器"/>
      <LINE TYPE="本文" X="620" Y="300" WIDTH="200" HEIGHT="18" ORDER="11" STRING="台形3つ穴"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="本文" X="80" Y="380" WIDTH="680" HEIGHT="18" ORDER="12" STRING="好みに合わせて選択してください。"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    (tmp_path / "page_0001.xml").write_text(xml_table, encoding="utf-8")
    md = build_structured_markdown(str(tmp_path), image_dir=None)

    assert "## ドリッパー比較表" in md
    assert "代表的な製品の特徴は以下の通りです。" in md
    assert "| 製品名" in md
    assert "| ---" in md
    assert "円すい\\|高速" in md
    assert "カリタ102" in md
    assert "好みに合わせて選択してください。" in md
    assert md.index("代表的な製品の特徴は以下の通りです。") < md.index("| 製品名") < md.index("好みに合わせて選択してください。")


def test_list_detection_standalone_marker_and_wrapping(tmp_path: Path):
    """
    箇条書き・番号付きリストの構造化、単独マーカー結合、および折り返し継続行の結合を検証。
    """
    xml_list = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1200" HEIGHT="1600">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="80" Y="80" WIDTH="320" HEIGHT="32" ORDER="1" STRING="抽出の基本手順"/>
      <LINE TYPE="本文" X="80" Y="140" WIDTH="500" HEIGHT="18" ORDER="2" STRING="・新鮮な豆を用意する"/>
      <LINE TYPE="本文" X="80" Y="175" WIDTH="500" HEIGHT="18" ORDER="3" STRING="• 適切な粗さに挽く"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="本文" X="80" Y="240" WIDTH="500" HEIGHT="18" ORDER="4" STRING="① お湯を沸かし、"/>
      <LINE TYPE="本文" X="100" Y="270" WIDTH="500" HEIGHT="18" ORDER="5" STRING="90度前後まで冷ます。"/>
      <LINE TYPE="本文" X="80" Y="305" WIDTH="500" HEIGHT="18" ORDER="6" STRING="(2) 30秒ほど蒸らす。"/>
      <LINE TYPE="本文" X="80" Y="340" WIDTH="30" HEIGHT="18" ORDER="7" STRING="3."/>
      <LINE TYPE="本文" X="120" Y="340" WIDTH="460" HEIGHT="18" ORDER="8" STRING="数回に分けて注ぐ。"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    (tmp_path / "page_0001.xml").write_text(xml_list, encoding="utf-8")
    md = build_structured_markdown(str(tmp_path), image_dir=None)

    assert "- 新鮮な豆を用意する\n- 適切な粗さに挽く" in md
    assert "1. お湯を沸かし、90度前後まで冷ます。\n2. 30秒ほど蒸らす。\n3. 数回に分けて注ぐ。" in md


def test_normalize_markdown_output_and_url_join():
    # URL の行跨ぎ結合でスペースが入らないこと
    assert join_two_text_segments("https://example.com/", "docs/guide") == "https://example.com/docs/guide"

    # detect_list_item の境界ケース（小数・日付は誤検出しない）
    assert detect_list_item("1.5倍にする") is None
    assert detect_list_item("2026年7月") is None
    assert detect_list_item("1. 項目A") == ("1.", "項目A")

    # ゼロ幅文字・連続改行・行末空白・見出し前後空行の正規化
    raw = "\ufeff# タイトル   \n本文1行目\u200b  \n\n\n\n## セクション\n本文2行目\n"
    expected = "# タイトル\n\n本文1行目\n\n## セクション\n\n本文2行目"
    assert normalize_markdown_output(raw) == expected


def _make_horiz_line(
    order: int,
    text: str,
    x: int,
    y: int,
    width: int,
    height: int = 18,
    line_type: str = "本文",
    heading_level: int = 0,
) -> StructuredLine:
    """テスト用の横書き StructuredLine を生成するヘルパー。"""
    return StructuredLine(
        page_idx=1,
        order=order,
        text=text,
        line_type=line_type,
        x=x,
        y=y,
        width=width,
        height=height,
        is_vertical=False,
        heading_level=heading_level,
    )


def test_table_centered_headers_and_left_aligned_data():
    """
    中央揃えヘッダ＋左揃えデータの3列表（抗菌薬比較表など）で、
    空列が挟まらず3列の表として正しく整形されることを検証する。
    """
    lines = [
        # ヘッダ行（各列の中央付近に配置）
        _make_horiz_line(1, "系統", x=165, y=200, width=40),
        _make_horiz_line(2, "特徴", x=410, y=200, width=40),
        _make_horiz_line(3, "使いどころ", x=790, y=200, width=100),
        # データ行1（左揃え）
        _make_horiz_line(4, "ペニシリン系", x=80, y=245, width=120),
        _make_horiz_line(5, "基本の抗菌薬", x=320, y=245, width=120),
        _make_horiz_line(6, "原因菌が感受性を示す感染症で使用する", x=620, y=245, width=360),
        # データ行2（左揃え）
        _make_horiz_line(7, "セフェム系", x=80, y=285, width=100),
        _make_horiz_line(8, "幅広い抗菌スペクトル", x=320, y=285, width=190),
        _make_horiz_line(9, "市中肺炎や尿路感染症などで用いる", x=620, y=285, width=320),
    ]

    result = detect_and_format_tables_in_page(
        lines, page_w=1200, page_h=1600, baseline_thickness=18.0
    )
    table_blocks = [l.table_markdown for l in result if l.table_markdown]
    assert len(table_blocks) == 1

    md_lines = table_blocks[0].splitlines()
    assert len(md_lines) == 4  # ヘッダ + 区切り線 + データ2行
    # 3列（パイプ記号4つ）で構成され、空列が挟まらないこと
    assert md_lines[0].count("|") == 4
    header_cells = [c.strip() for c in md_lines[0].strip("|").split("|")]
    assert header_cells == ["系統", "特徴", "使いどころ"]

    row1_cells = [c.strip() for c in md_lines[2].strip("|").split("|")]
    assert row1_cells == ["ペニシリン系", "基本の抗菌薬", "原因菌が感受性を示す感染症で使用する"]

    row2_cells = [c.strip() for c in md_lines[3].strip("|").split("|")]
    assert row2_cells == ["セフェム系", "幅広い抗菌スペクトル", "市中肺炎や尿路感染症などで用いる"]


def test_table_with_right_aligned_numeric_columns():
    """
    左揃え・中央揃えヘッダに対し、数値データ列が右揃えで配置されていても
    別列に分裂せず同一列に割り当てられることを検証する。
    """
    lines = [
        # ヘッダ行（列1: 左揃え, 列2: 中央揃え, 列3: 左揃え）
        _make_horiz_line(1, "項目名", x=80, y=200, width=70, height=16),
        _make_horiz_line(2, "件数", x=360, y=200, width=40, height=16),
        _make_horiz_line(3, "合計金額", x=520, y=200, width=80, height=16),
        # データ行1（数値列は右端揃え）
        _make_horiz_line(4, "コーヒー豆", x=80, y=240, width=100, height=16),
        _make_horiz_line(5, "120", x=385, y=240, width=30, height=16),
        _make_horiz_line(6, "12,800", x=555, y=240, width=60, height=16),
        # データ行2（桁数が少なく右揃えのため X 座標が大きく右に寄る）
        _make_horiz_line(7, "フィルター", x=80, y=280, width=90, height=16),
        _make_horiz_line(8, "5", x=403, y=280, width=12, height=16),
        _make_horiz_line(9, "450", x=585, y=280, width=30, height=16),
    ]

    result = detect_and_format_tables_in_page(
        lines, page_w=1200, page_h=1600, baseline_thickness=16.0
    )
    table_blocks = [l.table_markdown for l in result if l.table_markdown]
    assert len(table_blocks) == 1

    md_lines = table_blocks[0].splitlines()
    assert len(md_lines) == 4
    assert md_lines[0].count("|") == 4
    assert [c.strip() for c in md_lines[0].strip("|").split("|")] == ["項目名", "件数", "合計金額"]
    assert [c.strip() for c in md_lines[2].strip("|").split("|")] == ["コーヒー豆", "120", "12,800"]
    assert [c.strip() for c in md_lines[3].strip("|").split("|")] == ["フィルター", "5", "450"]


def test_table_with_wrapped_cell_and_sparse_row():
    """
    セル内折り返し（単一セルの継続行）や一部列が空の行を挟む表でも、
    表が上下に分断されず1つの表として出力され、折り返しテキストが結合されることを検証する。
    """
    lines = [
        # ヘッダ行
        _make_horiz_line(1, "薬剤名", x=80, y=200, width=70),
        _make_horiz_line(2, "分類", x=300, y=200, width=50),
        _make_horiz_line(3, "備考", x=520, y=200, width=50),
        # 1行目＋右列の折り返し継続行（単一セル）
        _make_horiz_line(4, "アモキシシリン", x=80, y=240, width=130),
        _make_horiz_line(5, "ペニシリン", x=300, y=240, width=90),
        _make_horiz_line(6, "小児にも使用される", x=520, y=240, width=160),
        _make_horiz_line(7, "標準的な第一選択薬", x=520, y=264, width=160),
        # 2行目（中央の分類セルが空）
        _make_horiz_line(8, "セフトリアキソン", x=80, y=305, width=150),
        _make_horiz_line(9, "1日1回投与が可能", x=520, y=305, width=150),
        # 3行目
        _make_horiz_line(10, "レボフロキサシン", x=80, y=345, width=150),
        _make_horiz_line(11, "キノロン", x=300, y=345, width=80),
        _make_horiz_line(12, "腎機能に応じた調整", x=520, y=345, width=160),
    ]

    result = detect_and_format_tables_in_page(
        lines, page_w=1200, page_h=1600, baseline_thickness=18.0
    )
    table_blocks = [l.table_markdown for l in result if l.table_markdown]
    # 上下に分断されず1つの表として出力されること
    assert len(table_blocks) == 1

    md_lines = table_blocks[0].splitlines()
    assert len(md_lines) == 5  # ヘッダ + 区切り線 + データ3行
    row1_cells = [c.strip() for c in md_lines[2].strip("|").split("|")]
    assert row1_cells[0] == "アモキシシリン"
    assert row1_cells[1] == "ペニシリン"
    assert "小児にも使用される" in row1_cells[2]
    assert "標準的な第一選択薬" in row1_cells[2]

    row2_cells = [c.strip() for c in md_lines[3].strip("|").split("|")]
    assert row2_cells == ["セフトリアキソン", "", "1日1回投与が可能"]

    row3_cells = [c.strip() for c in md_lines[4].strip("|").split("|")]
    assert row3_cells == ["レボフロキサシン", "キノロン", "腎機能に応じた調整"]


def test_table_header_not_promoted_to_heading_in_markdown_builder(tmp_path: Path):
    """
    表の1行目（同一Y帯に3セル並んだヘッダ）が TYPE="タイトル本文" 相当で見出し昇格されやすい条件でも、
    見出しとして切り離されず表の1行目に含まれることを統合テストで検証する。
    """
    xml_table_header = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1200" HEIGHT="1600">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="80" Y="80" WIDTH="300" HEIGHT="32" ORDER="1" STRING="抗菌薬の使い分け"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.93">
      <LINE TYPE="タイトル本文" X="140" Y="180" WIDTH="50" HEIGHT="24" ORDER="2" STRING="系統"/>
      <LINE TYPE="タイトル本文" X="400" Y="180" WIDTH="50" HEIGHT="24" ORDER="3" STRING="特徴"/>
      <LINE TYPE="タイトル本文" X="760" Y="180" WIDTH="110" HEIGHT="24" ORDER="4" STRING="使いどころ"/>

      <LINE TYPE="本文" X="80" Y="230" WIDTH="120" HEIGHT="18" ORDER="5" STRING="ペニシリン系"/>
      <LINE TYPE="本文" X="320" Y="230" WIDTH="120" HEIGHT="18" ORDER="6" STRING="基本の抗菌薬"/>
      <LINE TYPE="本文" X="620" Y="230" WIDTH="320" HEIGHT="18" ORDER="7" STRING="感受性のある感染症で使用"/>

      <LINE TYPE="本文" X="80" Y="270" WIDTH="100" HEIGHT="18" ORDER="8" STRING="セフェム系"/>
      <LINE TYPE="本文" X="320" Y="270" WIDTH="180" HEIGHT="18" ORDER="9" STRING="幅広い抗菌スペクトル"/>
      <LINE TYPE="本文" X="620" Y="270" WIDTH="300" HEIGHT="18" ORDER="10" STRING="市中肺炎や尿路感染症"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    (tmp_path / "page_0001.xml").write_text(xml_table_header, encoding="utf-8")
    md = build_structured_markdown(str(tmp_path), image_dir=None)

    assert "## 抗菌薬の使い分け" in md
    # 表ヘッダの各セルが見出しとして切り離されないこと
    assert "## 系統" not in md
    assert "### 系統" not in md
    assert "## 特徴" not in md
    assert "## 使いどころ" not in md

    # 表の1行目にヘッダが含まれ、データ行と1つのテーブルを構成していること
    table_lines = [line for line in md.splitlines() if line.startswith("|")]
    assert len(table_lines) == 4
    header_cells = [c.strip() for c in table_lines[0].strip("|").split("|")]
    assert header_cells == ["系統", "特徴", "使いどころ"]
    assert "ペニシリン系" in table_lines[2]


def test_two_column_prose_not_misdetected_as_table():
    """
    横長見開きページの2段組長文テキストが表として誤検出されないことを維持検証する。
    """
    lines = [
        _make_horiz_line(1, "左段の文章は一定の長さを持っており、ここで文が終わります。", x=80, y=200, width=540),
        _make_horiz_line(2, "右段の文章も同様に段落として構成され、句点で終わります。", x=880, y=200, width=540),
        _make_horiz_line(3, "次の行も通常の本文として左右に分かれて配置されています。", x=80, y=240, width=540),
        _make_horiz_line(4, "このレイアウトは表ではなく見開きの2段組本文を示します。", x=880, y=240, width=540),
        _make_horiz_line(5, "さらに3行目が続いても段落としてそのまま出力されます。", x=80, y=280, width=540),
        _make_horiz_line(6, "表検出ロジックはこれを除外し、通常の本文を保持します。", x=880, y=280, width=540),
    ]

    result = detect_and_format_tables_in_page(
        lines, page_w=1600, page_h=1000, baseline_thickness=18.0
    )
    assert len(result) == len(lines)
    assert all(not l.table_markdown for l in result)


def test_table_bridging_cell_merges_short_left_and_centered_header():
    """
    短い左揃えセル＋中央揃えヘッダ＋長い左揃え架橋セルが同一列に混在しても、
    架橋セルによって列クラスタが統合され、空列に分裂しないことを検証する。
    """
    lines = [
        # ヘッダ行（3列目「使いどころ」は中央付近に配置）
        _make_horiz_line(1, "系統", x=120, y=200, width=40),
        _make_horiz_line(2, "特徴", x=380, y=200, width=40),
        _make_horiz_line(3, "使いどころ", x=790, y=200, width=100),
        # データ行1（3列目が短い左揃えセル）
        _make_horiz_line(4, "ペニシリン系", x=80, y=245, width=120),
        _make_horiz_line(5, "基本の抗菌薬", x=320, y=245, width=120),
        _make_horiz_line(6, "なし", x=620, y=245, width=36),
        # データ行2（3列目が短いセルと中央揃えヘッダの両区間をまたぐ長い架橋セル）
        _make_horiz_line(7, "セフェム系", x=80, y=285, width=100),
        _make_horiz_line(8, "幅広い抗菌スペクトル", x=320, y=285, width=190),
        _make_horiz_line(9, "原因菌が感受性を示す感染症で使用する", x=620, y=285, width=360),
    ]

    result = detect_and_format_tables_in_page(
        lines, page_w=1200, page_h=1600, baseline_thickness=18.0
    )
    table_blocks = [l.table_markdown for l in result if l.table_markdown]
    assert len(table_blocks) == 1

    md_lines = table_blocks[0].splitlines()
    assert len(md_lines) == 4
    assert md_lines[0].count("|") == 4
    assert [c.strip() for c in md_lines[0].strip("|").split("|")] == ["系統", "特徴", "使いどころ"]
    assert [c.strip() for c in md_lines[2].strip("|").split("|")] == ["ペニシリン系", "基本の抗菌薬", "なし"]
    assert [c.strip() for c in md_lines[3].strip("|").split("|")] == [
        "セフェム系",
        "幅広い抗菌スペクトル",
        "原因菌が感受性を示す感染症で使用する",
    ]


def test_table_bridging_cell_merges_left_header_and_right_aligned_numbers():
    """
    左揃えヘッダ＋短い右揃え数値＋長い右揃え数値（架橋セル）が混在しても、
    列が分裂せず同一列として出力されることを検証する。
    """
    lines = [
        # ヘッダ行（3列目「金額(円)」は左揃え）
        _make_horiz_line(1, "項目名", x=80, y=200, width=70, height=16),
        _make_horiz_line(2, "件数", x=300, y=200, width=40, height=16),
        _make_horiz_line(3, "金額(円)", x=500, y=200, width=70, height=16),
        # データ行1（3列目は短い右揃え数値）
        _make_horiz_line(4, "コーヒー", x=80, y=240, width=80, height=16),
        _make_horiz_line(5, "2", x=320, y=240, width=14, height=16),
        _make_horiz_line(6, "100", x=600, y=240, width=30, height=16),
        # データ行2（3列目は左揃えヘッダと右揃え数値をまたぐ長い右揃え数値）
        _make_horiz_line(7, "エスプレッソマシン", x=80, y=280, width=160, height=16),
        _make_horiz_line(8, "1", x=320, y=280, width=14, height=16),
        _make_horiz_line(9, "1,234,567", x=540, y=280, width=90, height=16),
    ]

    result = detect_and_format_tables_in_page(
        lines, page_w=1200, page_h=1600, baseline_thickness=16.0
    )
    table_blocks = [l.table_markdown for l in result if l.table_markdown]
    assert len(table_blocks) == 1

    md_lines = table_blocks[0].splitlines()
    assert len(md_lines) == 4
    assert md_lines[0].count("|") == 4
    assert [c.strip() for c in md_lines[0].strip("|").split("|")] == ["項目名", "件数", "金額(円)"]
    assert [c.strip() for c in md_lines[2].strip("|").split("|")] == ["コーヒー", "2", "100"]
    assert [c.strip() for c in md_lines[3].strip("|").split("|")] == ["エスプレッソマシン", "1", "1,234,567"]


def test_table_header_not_promoted_with_long_period_description_cell(tmp_path: Path):
    """
    41〜80文字かつ末尾に句点「。」を含む説明セルを含む3列表であっても、
    見出し誤昇格抑止が機能し、ヘッダが見出しとして切り離されないことを検証する。
    """
    xml_table = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1200" HEIGHT="1600">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="80" Y="80" WIDTH="300" HEIGHT="32" ORDER="1" STRING="抗菌薬一覧"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.93">
      <LINE TYPE="タイトル本文" X="140" Y="180" WIDTH="50" HEIGHT="24" ORDER="2" STRING="系統"/>
      <LINE TYPE="タイトル本文" X="400" Y="180" WIDTH="50" HEIGHT="24" ORDER="3" STRING="特徴"/>
      <LINE TYPE="タイトル本文" X="760" Y="180" WIDTH="110" HEIGHT="24" ORDER="4" STRING="使いどころ"/>

      <LINE TYPE="本文" X="80" Y="230" WIDTH="120" HEIGHT="18" ORDER="5" STRING="ペニシリン系"/>
      <LINE TYPE="本文" X="320" Y="230" WIDTH="120" HEIGHT="18" ORDER="6" STRING="基本の抗菌薬"/>
      <LINE TYPE="本文" X="620" Y="230" WIDTH="480" HEIGHT="18" ORDER="7" STRING="原因菌が感受性を示す場合に第一選択として使用され、日常診療でも頻用される代表的な抗菌薬です。"/>

      <LINE TYPE="本文" X="80" Y="270" WIDTH="100" HEIGHT="18" ORDER="8" STRING="セフェム系"/>
      <LINE TYPE="本文" X="320" Y="270" WIDTH="180" HEIGHT="18" ORDER="9" STRING="幅広い抗菌スペクトル"/>
      <LINE TYPE="本文" X="620" Y="270" WIDTH="360" HEIGHT="18" ORDER="10" STRING="市中肺炎や尿路感染症などで選択されます。"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    (tmp_path / "page_0001.xml").write_text(xml_table, encoding="utf-8")
    md = build_structured_markdown(str(tmp_path), image_dir=None)

    assert "## 抗菌薬一覧" in md
    assert "## 系統" not in md
    assert "## 特徴" not in md
    assert "## 使いどころ" not in md

    table_lines = [line for line in md.splitlines() if line.startswith("|")]
    assert len(table_lines) == 4
    assert [c.strip() for c in table_lines[0].strip("|").split("|")] == ["系統", "特徴", "使いどころ"]
    assert "原因菌が感受性を示す場合に第一選択として使用され、日常診療でも頻用される代表的な抗菌薬です。" in table_lines[2]


def test_table_trailing_wrapped_cell_merged_into_last_row():
    """
    表の最終データ行にある折り返し継続行（単一セル）が表の外に平文としてこぼれ落ちず、
    最終行の該当セルへ結合されることを検証する。
    """
    lines = [
        # ヘッダ行
        _make_horiz_line(1, "薬剤名", x=80, y=200, width=70),
        _make_horiz_line(2, "分類", x=300, y=200, width=50),
        _make_horiz_line(3, "備考", x=520, y=200, width=50),
        # 1行目
        _make_horiz_line(4, "アモキシシリン", x=80, y=240, width=130),
        _make_horiz_line(5, "ペニシリン", x=300, y=240, width=90),
        _make_horiz_line(6, "標準的な第一選択薬", x=520, y=240, width=160),
        # 最終データ行＋右列の折り返し継続行（単一セル）
        _make_horiz_line(7, "レボフロキサシン", x=80, y=280, width=150),
        _make_horiz_line(8, "キノロン", x=300, y=280, width=80),
        _make_horiz_line(9, "腎機能に応じた用量調整が", x=520, y=280, width=200),
        _make_horiz_line(10, "必要になる場合がある", x=520, y=304, width=170),
        # 表の後に続く通常段落（十分に離れている）
        _make_horiz_line(11, "※詳細は添付文書を確認してください。", x=80, y=400, width=320),
    ]

    result = detect_and_format_tables_in_page(
        lines, page_w=1200, page_h=1600, baseline_thickness=18.0
    )
    table_blocks = [l.table_markdown for l in result if l.table_markdown]
    assert len(table_blocks) == 1

    # 折り返し継続行が表の外に平文として残っていないこと
    plain_texts = [l.text for l in result if not l.table_markdown]
    assert plain_texts == ["※詳細は添付文書を確認してください。"]

    md_lines = table_blocks[0].splitlines()
    assert len(md_lines) == 4
    last_row_cells = [c.strip() for c in md_lines[3].strip("|").split("|")]
    assert last_row_cells[0] == "レボフロキサシン"
    assert last_row_cells[1] == "キノロン"
    assert "腎機能に応じた用量調整が" in last_row_cells[2]
    assert "必要になる場合がある" in last_row_cells[2]


def test_composite_layout_fullwidth_lead_left_prose_and_right_table():
    """
    横長ページにおいて「上部：全幅見出し＋全幅リード文」「下部左：本文カラム」「下部右：2列表」
    の複合レイアウトを処理したとき、
    1. 全幅見出し・リード文が先頭に維持されること
    2. 左本文カラムが表に混入せず通常の文章として出力されること
    3. 右側の2列表が2列の正しい GFM テーブルとして出力されること
    を検証する。
    """
    page_w, page_h = 1200, 800

    # 上部：全幅見出し＋全幅リード文（ページ中央 x=600 を跨ぐ幅広行を含む）
    header_and_lead = [
        _make_horiz_line(
            1,
            "高齢者における生活機能評価の基本",
            x=80,
            y=50,
            width=1040,
            height=30,
            line_type="タイトル本文",
            heading_level=2,
        ),
        _make_horiz_line(
            2,
            "高齢者の自立支援では、日常生活動作（ADL）と手段的日常生活動作（IADL）の両面から",
            x=80,
            y=105,
            width=1040,
        ),
        _make_horiz_line(
            3,
            "生活機能を評価し、早期に変化を捉えることが重要である。",
            x=80,
            y=138,
            width=700,
        ),
    ]

    # 下部左：本文カラム（10行の日本語文章）
    left_prose_texts = [
        "外来や在宅医療の現場では、病状の把握だけでなく",
        "日々の暮らしの自立度を確認することが欠かせない。",
        "特に高齢の患者では、疾患の進行や環境の変化により",
        "身の回りの動作が少しずつ難しくなることがある。",
        "家族からの聞き取りとあわせて客観的な指標を用いると、",
        "支援が必要な領域を漏れなく整理しやすくなる。",
        "基本的な身の回り動作を確認する際には、英語の頭文字を",
        "組み合わせた覚えやすい語呂合わせが広く使われている。",
        "また、より応用的な生活動作については別の指標を用いて",
        "段階的に評価を進めることが推奨されている。",
    ]
    left_prose = [
        _make_horiz_line(
            4 + i,
            text,
            x=80,
            y=210 + i * 32,
            width=480,
        )
        for i, text in enumerate(left_prose_texts)
    ]

    # 下部右：2列表（DEATH / ADL 項目）
    right_table_rows = [
        ("項目", "評価内容"),
        ("Dressing", "着替え"),
        ("Eating", "食事"),
        ("Ambulating", "歩行・移動"),
        ("Toileting", "排泄"),
        ("Hygiene", "整容・入浴"),
    ]
    right_table = []
    order = 20
    for idx, (col1, col2) in enumerate(right_table_rows):
        y = 210 + idx * 42
        right_table.append(_make_horiz_line(order, col1, x=640, y=y, width=140))
        right_table.append(_make_horiz_line(order + 1, col2, x=860, y=y, width=160))
        order += 2

    lines = header_and_lead + left_prose + right_table

    # 読み順再構築と表検出を実行
    reordered = reorder_horizontal_spread_lines(lines, page_w=page_w, page_h=page_h)
    result = detect_and_format_tables_in_page(
        reordered, page_w=page_w, page_h=page_h, baseline_thickness=18.0
    )

    # 1. 全幅見出し・リード文が先頭に維持されていること
    assert len(result) >= 3
    assert result[0].text == "高齢者における生活機能評価の基本"
    assert result[1].text == "高齢者の自立支援では、日常生活動作（ADL）と手段的日常生活動作（IADL）の両面から"
    assert result[2].text == "生活機能を評価し、早期に変化を捉えることが重要である。"
    assert all(not r.table_markdown for r in result[:3])

    # 2. 左本文カラムが表に混入せず、通常の文章として順序通り出力されること
    plain_texts = [r.text for r in result if not r.table_markdown]
    for prose_line in left_prose_texts:
        assert prose_line in plain_texts

    table_blocks = [r.table_markdown for r in result if r.table_markdown]
    assert len(table_blocks) == 1
    table_md = table_blocks[0]
    for prose_line in left_prose_texts:
        assert prose_line not in table_md

    # 左本文がリード文の後かつ表の前に配置されていること
    table_idx = next(i for i, r in enumerate(result) if r.table_markdown)
    last_prose_idx = max(i for i, r in enumerate(result) if r.text == left_prose_texts[-1])
    assert 2 < last_prose_idx < table_idx

    # 3. 右側の2列表が2列の正しい GFM テーブルとして出力されること
    md_lines = table_md.splitlines()
    assert len(md_lines) == 7  # ヘッダ + 区切り線 + データ5行
    assert all(line.count("|") == 3 for line in md_lines)
    assert [c.strip() for c in md_lines[0].strip("|").split("|")] == ["項目", "評価内容"]
    assert [c.strip() for c in md_lines[2].strip("|").split("|")] == ["Dressing", "着替え"]
    assert [c.strip() for c in md_lines[6].strip("|").split("|")] == ["Hygiene", "整容・入浴"]


def test_table_with_spanning_subheaders_death_and_shaft():
    """
    2列幅を跨ぐサブヘッダ行（1セル結合行）を含む表において、
    「DEATH (ADLを見る) → 5行のデータ → SHAFT (IADLを見る) → 5行のデータ」の構造が、
    1. 末尾の引用ブロック等へ飛ばされないこと
    2. 直前セルの折り返し行として誤結合されないこと
    3. サブヘッダとそれぞれの2列表が元の順序通りに出力されること
    を検証する。
    """
    death_rows = [
        ("Dressing", "着替え"),
        ("Eating", "食事"),
        ("Ambulating", "歩行・移動"),
        ("Toileting", "排泄"),
        ("Hygiene", "整容・入浴"),
    ]
    shaft_rows = [
        ("Shopping", "買い物"),
        ("Housework", "家事"),
        ("Accounting", "金銭管理"),
        ("Food preparation", "食事の準備"),
        ("Transportation", "交通機関の利用"),
    ]

    lines = [
        # サブヘッダ1（2列幅を跨ぐ1セル行）
        _make_horiz_line(1, "DEATH (ADLを見る)", x=100, y=180, width=460, height=20),
    ]
    order = 2
    for idx, (col1, col2) in enumerate(death_rows):
        y = 220 + idx * 40
        lines.append(_make_horiz_line(order, col1, x=100, y=y, width=140))
        lines.append(_make_horiz_line(order + 1, col2, x=360, y=y, width=150))
        order += 2

    # サブヘッダ2（2列幅を跨ぐ1セル行）
    lines.append(_make_horiz_line(order, "SHAFT (IADLを見る)", x=100, y=430, width=460, height=20))
    order += 1

    for idx, (col1, col2) in enumerate(shaft_rows):
        y = 470 + idx * 40
        lines.append(_make_horiz_line(order, col1, x=100, y=y, width=180))
        lines.append(_make_horiz_line(order + 1, col2, x=360, y=y, width=160))
        order += 2

    result = detect_and_format_tables_in_page(
        lines, page_w=1200, page_h=800, baseline_thickness=18.0
    )

    # サブヘッダが独立行として保持され、末尾へ飛ばされていないこと
    output_segments = [r.table_markdown if r.table_markdown else r.text for r in result]
    death_idx = next(
        (i for i, seg in enumerate(output_segments) if "DEATH (ADLを見る)" in seg and not seg.startswith("|")),
        None,
    )
    shaft_idx = next(
        (i for i, seg in enumerate(output_segments) if "SHAFT (IADLを見る)" in seg and not seg.startswith("|")),
        None,
    )
    assert death_idx is not None, f"DEATH サブヘッダが独立行として保持されていません: {output_segments}"
    assert shaft_idx is not None, f"SHAFT サブヘッダが独立行として保持されていません: {output_segments}"

    table_indices = [i for i, r in enumerate(result) if r.table_markdown]
    assert len(table_indices) == 2, f"ADL表とIADL表の2つに分割されるべきです: {output_segments}"

    adl_table_idx, iadl_table_idx = table_indices
    # 順序検証：DEATH -> ADL表 -> SHAFT -> IADL表
    assert death_idx < adl_table_idx < shaft_idx < iadl_table_idx

    adl_table_md = result[adl_table_idx].table_markdown
    iadl_table_md = result[iadl_table_idx].table_markdown

    # 折り返し行として前セルへ誤結合されていないこと
    assert "SHAFT (IADLを見る)" not in adl_table_md

    # それぞれの表が2列の正しい GFM テーブルであること
    adl_lines = adl_table_md.splitlines()
    iadl_lines = iadl_table_md.splitlines()
    assert all(line.count("|") == 3 for line in adl_lines)
    assert all(line.count("|") == 3 for line in iadl_lines)

    for col1, col2 in death_rows:
        assert col1 in adl_table_md
        assert col2 in adl_table_md
    for col1, col2 in shaft_rows:
        assert col1 in iadl_table_md
        assert col2 in iadl_table_md


def test_table_with_broken_order_column_major_two_columns():
    """
    壊れた ORDER（左列上から下 → 右列上から下）で並んだ 2 列表のセルを
    detect_and_format_tables_in_page へ渡しても、Y 帯ごとに正しく統合されて
    2 列の GFM テーブルとして出力されることを検証する。
    """
    rows = [
        ("Dressing", "着替え"),
        ("Eating", "食事"),
        ("Ambulating", "移動、歩行"),
        ("Toileting", "排泄"),
        ("Hygiene", "衛生、入浴状況"),
    ]

    # OCR の壊れた出力順（左列全体 → 右列全体）を再現
    left_cells = [
        _make_horiz_line(1 + idx, col1, x=100, y=200 + idx * 42, width=140)
        for idx, (col1, _) in enumerate(rows)
    ]
    right_cells = [
        _make_horiz_line(1 + len(rows) + idx, col2, x=360, y=200 + idx * 42, width=180)
        for idx, (_, col2) in enumerate(rows)
    ]
    lines = left_cells + right_cells

    result = detect_and_format_tables_in_page(
        lines, page_w=1200, page_h=800, baseline_thickness=18.0
    )

    # 平文へ崩れ落ちず、1 つの 2 列 GFM テーブルとして出力されること
    plain_texts = [r.text for r in result if not r.table_markdown]
    assert plain_texts == []

    table_blocks = [r.table_markdown for r in result if r.table_markdown]
    assert len(table_blocks) == 1

    md_lines = table_blocks[0].splitlines()
    # 先頭行（ヘッダ扱い）＋区切り線＋データ4行＝計6行
    assert len(md_lines) == 6
    assert all(line.count("|") == 3 for line in md_lines)

    data_lines = [md_lines[0], *md_lines[2:]]
    for line, expected_pair in zip(data_lines, rows, strict=True):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells == list(expected_pair)


@pytest.mark.parametrize("page_w,page_h", [(900, 1000), (1200, 800)])
def test_composite_layout_broken_order_portrait_and_landscape(page_w: int, page_h: int):
    """
    壊れた ORDER（左本文の行順乱れ・全幅リード文の後回し・右表の左列→右列分離）を持つ
    混在レイアウトを縦長気味 (900x1000) と横長 (1200x800) の両方で処理したとき、
    1. 全幅見出し・リード文が先頭に配置されること
    2. 左本文が上から下の正しい順序で出力されること
    3. 右表がテキストに崩れず正しい 2 列 GFM テーブルになること
    を検証する。
    """
    # 全幅見出し＋全幅リード文（ページ中央を跨ぐ）
    header_and_lead = [
        _make_horiz_line(
            1,
            "高齢者における生活機能評価の基本",
            x=60,
            y=50,
            width=page_w - 120,
            height=30,
            line_type="タイトル本文",
            heading_level=2,
        ),
        _make_horiz_line(
            2,
            "高齢者の自立支援では、日常生活動作（ADL）の指標を用いて",
            x=60,
            y=105,
            width=page_w - 120,
        ),
        _make_horiz_line(
            3,
            "生活機能を評価し、早期に変化を捉えることが重要である。",
            x=60,
            y=138,
            width=int(page_w * 0.58),
        ),
    ]

    # 下部左：本文カラム（正しい上から下の順序）
    left_prose_texts = [
        "外来や在宅医療の現場では、病状の把握だけでなく",
        "日々の暮らしの自立度を確認することが欠かせない。",
        "特に高齢の患者では、疾患の進行や環境の変化により",
        "身の回りの動作が少しずつ難しくなることがある。",
        "家族からの聞き取りとあわせて客観的な指標を用いると、",
        "支援が必要な領域を漏れなく整理しやすくなる。",
    ]
    left_prose_width = int(page_w * 0.38)
    left_prose = [
        _make_horiz_line(
            10 + i,
            text,
            x=60,
            y=210 + i * 32,
            width=left_prose_width,
        )
        for i, text in enumerate(left_prose_texts)
    ]

    # 下部右：2 列表（左列全体 → 右列全体の壊れた ORDER を再現）
    table_rows = [
        ("Dressing", "着替え"),
        ("Eating", "食事"),
        ("Ambulating", "移動、歩行"),
        ("Toileting", "排泄"),
        ("Hygiene", "衛生、入浴状況"),
    ]
    right_col1_x = int(page_w * 0.54)
    right_col1_w = int(page_w * 0.16)
    right_col2_x = int(page_w * 0.74)
    right_col2_w = int(page_w * 0.20)

    right_table_col1 = [
        _make_horiz_line(
            30 + idx,
            col1,
            x=right_col1_x,
            y=210 + idx * 42,
            width=right_col1_w,
        )
        for idx, (col1, _) in enumerate(table_rows)
    ]
    right_table_col2 = [
        _make_horiz_line(
            40 + idx,
            col2,
            x=right_col2_x,
            y=210 + idx * 42,
            width=right_col2_w,
        )
        for idx, (_, col2) in enumerate(table_rows)
    ]

    # 実機不具合を再現する壊れた ORDER 順で入力を構成：
    # 左本文が「1行目 → 最終行 → 5行目 → 2行目 → 4行目 → 3行目」に乱れ、
    # 全幅見出し・リード文が左本文より後に置かれ、右表が左列→右列の順に並ぶ
    scrambled_left_prose = [
        left_prose[0],
        left_prose[5],
        left_prose[4],
        left_prose[1],
        left_prose[3],
        left_prose[2],
    ]
    broken_lines = (
        scrambled_left_prose + header_and_lead + right_table_col1 + right_table_col2
    )
    for new_order, line in enumerate(broken_lines, start=1):
        line.order = new_order

    reorder_fn = getattr(
        md_layout_utils,
        "reorder_horizontal_page_lines",
        reorder_horizontal_spread_lines,
    )
    reordered = reorder_fn(broken_lines, page_w=page_w, page_h=page_h)
    result = detect_and_format_tables_in_page(
        reordered, page_w=page_w, page_h=page_h, baseline_thickness=18.0
    )

    # 1. 全幅見出し・リード文が先頭に配置されていること
    assert len(result) >= 3
    assert result[0].text == "高齢者における生活機能評価の基本"
    assert result[1].text == "高齢者の自立支援では、日常生活動作（ADL）の指標を用いて"
    assert result[2].text == "生活機能を評価し、早期に変化を捉えることが重要である。"
    assert all(not r.table_markdown for r in result[:3])

    # 2. 左本文が上から下の正しい順序で、表の前に出力されていること
    table_indices = [i for i, r in enumerate(result) if r.table_markdown]
    assert len(table_indices) == 1
    table_idx = table_indices[0]

    prose_before_table = [
        r.text for r in result[3:table_idx] if not r.table_markdown
    ]
    assert prose_before_table == left_prose_texts

    # 3. 右表がテキストに崩れず正しい 2 列 GFM テーブルとして出力されていること
    table_md = result[table_idx].table_markdown
    for prose_line in left_prose_texts:
        assert prose_line not in table_md

    md_lines = table_md.splitlines()
    assert len(md_lines) == 6
    assert all(line.count("|") == 3 for line in md_lines)
    data_lines = [md_lines[0], *md_lines[2:]]
    for line, expected_pair in zip(data_lines, table_rows, strict=True):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells == list(expected_pair)


def test_composite_layout_narrow_prose_table_gap_and_wide_inner_table_gap():
    """
    左本文10行の右端と右2列表の左端の隙間が狭く（12px）、
    右表内の列間（40px）の方が広い混在レイアウトにおいて、
    reorder_horizontal_page_lines + detect_and_format_tables_in_page を通しても、
    1. 表の真ん中で分割されず、左本文と右表が綺麗に分離されること
    2. 左本文の途中に右表のセル（Hygiene 等）がめり込まないこと
    3. 右表が2列の正しい GFM テーブルとして出力されること
    を検証する。
    """
    page_w, page_h = 1000, 1200

    # 上部：全幅見出し＋全幅リード文
    header_and_lead = [
        _make_horiz_line(
            1,
            "高齢者における生活機能評価の指標",
            x=60,
            y=50,
            width=880,
            height=30,
            line_type="タイトル本文",
            heading_level=2,
        ),
        _make_horiz_line(
            2,
            "日常の生活動作を確認する際には、簡潔な語呂合わせを用いて全体像を把握する。",
            x=60,
            y=105,
            width=860,
        ),
    ]

    # 左本文10行：x=60, width=410 → 右端=470
    left_prose_texts = [
        "外来や在宅医療の現場では、病状の把握だけでなく",
        "日々の暮らしの自立度を確認することが欠かせない。",
        "特に高齢の患者では、疾患の進行や環境の変化により",
        "身の回りの動作が少しずつ難しくなることがある。",
        "家族からの聞き取りとあわせて客観的な指標を用いると、",
        "支援が必要な領域を漏れなく整理しやすくなる。",
        "基本的な身の回り動作を確認する際には、英語の頭文字を",
        "組み合わせた覚えやすい語呂合わせが広く使われている。",
        "それぞれの項目を順番に確認していくことで、",
        "生活上の変化を早期に見つけやすくなる。",
    ]
    left_prose = [
        _make_horiz_line(
            10 + i,
            text,
            x=60,
            y=190 + i * 32,
            width=410,
        )
        for i, text in enumerate(left_prose_texts)
    ]

    # 右2列表：
    # 左本文右端(470)との隙間は 12px（x=482）、
    # 表内の1列目右端(602)と2列目左端(642)の隙間は 40px（ともに中央帯 35%〜65% 内）
    table_rows = [
        ("Dressing", "着替え"),
        ("Eating", "食事"),
        ("Ambulating", "移動、歩行"),
        ("Toileting", "排泄"),
        ("Hygiene", "衛生、入浴状況"),
    ]
    right_table_col1 = [
        _make_horiz_line(
            30 + idx,
            col1,
            x=482,
            y=190 + idx * 44,
            width=120,
        )
        for idx, (col1, _) in enumerate(table_rows)
    ]
    right_table_col2 = [
        _make_horiz_line(
            40 + idx,
            col2,
            x=642,
            y=190 + idx * 44,
            width=260,
        )
        for idx, (_, col2) in enumerate(table_rows)
    ]

    # 入力順は物理Y・X混在（左本文と右表が同じY帯に並走）
    lines = header_and_lead + left_prose + right_table_col1 + right_table_col2

    reordered = reorder_horizontal_page_lines(lines, page_w=page_w, page_h=page_h)
    result = detect_and_format_tables_in_page(
        reordered, page_w=page_w, page_h=page_h, baseline_thickness=18.0
    )

    # 左本文がすべて平文として順序通りに出力され、表セル（Hygiene 等）が途中にめり込まないこと
    table_indices = [i for i, r in enumerate(result) if r.table_markdown]
    assert len(table_indices) == 1, f"右表は1つのテーブルとして検出されるべきです: {result}"
    table_idx = table_indices[0]

    plain_before_table = [r.text for r in result[:table_idx] if not r.table_markdown]
    assert plain_before_table == [
        "高齢者における生活機能評価の指標",
        "日常の生活動作を確認する際には、簡潔な語呂合わせを用いて全体像を把握する。",
        *left_prose_texts,
    ]
    for col1, col2 in table_rows:
        assert all(col1 not in t and col2 not in t for t in plain_before_table)

    # 右表が2列の正しい GFM テーブルとして出力され、左本文が混入していないこと
    table_md = result[table_idx].table_markdown
    for prose_line in left_prose_texts:
        assert prose_line not in table_md

    md_lines = table_md.splitlines()
    assert len(md_lines) == 6  # ヘッダ扱い先頭行 + 区切り線 + データ4行
    assert all(line.count("|") == 3 for line in md_lines)
    data_lines = [md_lines[0], *md_lines[2:]]
    for line, expected_pair in zip(data_lines, table_rows, strict=True):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells == list(expected_pair)


def test_merge_wrapped_rows_does_not_merge_consecutive_short_data_rows():
    """
    短い単語・名詞句が縦に並ぶ連続データ行（直前セルが完結）において、
    行間が詰まっていても _merge_wrapped_rows が1行へ誤結合せず、
    別々の表行として出力することを検証する。
    """
    physical_rows = [
        {"cells": ["区分", "英語", "日本語"], "cy": 100.0},
        {"cells": ["1", "Dressing", "着替え"], "cy": 140.0},
        {"cells": ["2", "Eating", "食事"], "cy": 180.0},
        {"cells": ["3", "Ambulating", "移動、歩行"], "cy": 220.0},
        # 先頭列が空で行間が狭い（dy=26.0）独立したデータ行
        {"cells": ["", "Toileting", "排泄"], "cy": 246.0},
        {"cells": ["4", "Hygiene", "衛生、入浴状況"], "cy": 286.0},
    ]

    merged = _merge_wrapped_rows(physical_rows, baseline_thickness=18.0)

    assert len(merged) == 6
    assert merged[3] == ["3", "Ambulating", "移動、歩行"]
    assert merged[4] == ["", "Toileting", "排泄"]
    assert merged[5] == ["4", "Hygiene", "衛生、入浴状況"]


def test_table_subheader_death_not_quoted_alongside_left_prose(tmp_path: Path):
    """
    左本文と右表が並走し、右表の先頭行「DEATH (ADLを見る)」が
    TYPE="キャプション" 等で is_caption_or_note=True に分類されやすい条件でも、
    引用ブロック（> ...）にならず表直前に配置されることを検証する。
    """
    xml_page = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1000" HEIGHT="1200">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="60" Y="50" WIDTH="860" HEIGHT="30" ORDER="1" STRING="高齢者における生活機能評価の基本"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="本文" X="60" Y="180" WIDTH="410" HEIGHT="18" ORDER="2" STRING="外来や在宅医療の現場では、病状の把握だけでなく"/>
      <LINE TYPE="本文" X="60" Y="212" WIDTH="410" HEIGHT="18" ORDER="3" STRING="日々の暮らしの自立度を確認することが欠かせない。"/>
      <LINE TYPE="本文" X="60" Y="244" WIDTH="410" HEIGHT="18" ORDER="4" STRING="特に高齢の患者では、疾患の進行や環境の変化により"/>
      <LINE TYPE="本文" X="60" Y="276" WIDTH="410" HEIGHT="18" ORDER="5" STRING="身の回りの動作が少しずつ難しくなることがある。"/>
      <LINE TYPE="本文" X="60" Y="308" WIDTH="410" HEIGHT="18" ORDER="6" STRING="家族からの聞き取りとあわせて客観的な指標を用いると、"/>
      <LINE TYPE="本文" X="60" Y="340" WIDTH="410" HEIGHT="18" ORDER="7" STRING="支援が必要な領域を漏れなく整理しやすくなる。"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="キャプション" X="482" Y="180" WIDTH="380" HEIGHT="20" ORDER="8" STRING="DEATH (ADLを見る)"/>
      <LINE TYPE="本文" X="482" Y="220" WIDTH="120" HEIGHT="18" ORDER="9" STRING="Dressing"/>
      <LINE TYPE="本文" X="642" Y="220" WIDTH="220" HEIGHT="18" ORDER="10" STRING="着替え"/>
      <LINE TYPE="本文" X="482" Y="262" WIDTH="120" HEIGHT="18" ORDER="11" STRING="Eating"/>
      <LINE TYPE="本文" X="642" Y="262" WIDTH="220" HEIGHT="18" ORDER="12" STRING="食事"/>
      <LINE TYPE="本文" X="482" Y="304" WIDTH="120" HEIGHT="18" ORDER="13" STRING="Ambulating"/>
      <LINE TYPE="本文" X="642" Y="304" WIDTH="220" HEIGHT="18" ORDER="14" STRING="移動、歩行"/>
      <LINE TYPE="本文" X="482" Y="346" WIDTH="120" HEIGHT="18" ORDER="15" STRING="Toileting"/>
      <LINE TYPE="本文" X="642" Y="346" WIDTH="220" HEIGHT="18" ORDER="16" STRING="排泄"/>
      <LINE TYPE="本文" X="482" Y="388" WIDTH="120" HEIGHT="18" ORDER="17" STRING="Hygiene"/>
      <LINE TYPE="本文" X="642" Y="388" WIDTH="220" HEIGHT="18" ORDER="18" STRING="衛生、入浴状況"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    (tmp_path / "page_0001.xml").write_text(xml_page, encoding="utf-8")
    md = build_structured_markdown(str(tmp_path), image_dir=None)

    assert "DEATH (ADLを見る)" in md
    assert "> DEATH (ADLを見る)" not in md
    assert "| Dressing" in md
    assert "着替え" in md
    assert "| Hygiene" in md
    assert "衛生、入浴状況" in md
    assert md.index("DEATH (ADLを見る)") < md.index("| Dressing")


def test_composite_layout_pitch_diff_and_spanning_subheaders_no_zone_split():
    """
    左本文10行（ピッチ 32px）と右2列表＋右表全幅サブヘッダ
    （DEATH (ADLを見る) / SHAFT (IADLを見る)、ピッチ 40px で左本文と y_tol 以上ズレる行がある）
    が混在するページにおいて、reorder_horizontal_page_lines が2カラムゾーンを分断せず
    「全幅リード文 → 左本文10行全部 → 右表全部」の順に出力することを検証する。
    """
    page_w, page_h = 1000, 1200

    # 上部：全幅見出し＋全幅リード文
    header_and_lead = [
        _make_horiz_line(
            1,
            "高齢者における生活機能評価の指標",
            x=60,
            y=50,
            width=880,
            height=30,
            line_type="タイトル本文",
            heading_level=2,
        ),
        _make_horiz_line(
            2,
            "日常の生活動作を確認する際には、簡潔な語呂合わせを用いて全体像を把握する。",
            x=60,
            y=105,
            width=860,
        ),
    ]

    # 下部左：本文10行（ピッチ 32px、x=60, width=360 → 右端=420）
    left_prose_texts = [
        "外来や在宅医療の現場では、病状の把握だけでなく",
        "日々の暮らしの自立度を確認することが欠かせない。",
        "特に高齢の患者では、疾患の進行や環境の変化により",
        "身の回りの動作が少しずつ難しくなることがある。",
        "家族からの聞き取りとあわせて客観的な指標を用いると、",
        "支援が必要な領域を漏れなく整理しやすくなる。",
        "基本的な身の回り動作を確認する際には、英語の頭文字を",
        "組み合わせた覚えやすい語呂合わせが広く使われている。",
        "より応用的な生活動作については別の指標を用いて、",
        "清潔を保てない要因や支援内容を段階的に確認する。",
    ]
    left_prose = [
        _make_horiz_line(
            10 + i,
            text,
            x=60,
            y=190 + i * 32,
            width=360,
        )
        for i, text in enumerate(left_prose_texts)
    ]

    # 下部右：2列表＋右表全幅サブヘッダ（ピッチ 40px）
    # x=440, width=350（中心=615）で中央帯にあり、y=430 の SHAFT は左本文(414, 446)から y_tol 以上ズレる
    death_rows = [
        ("Dressing", "着替え"),
        ("Eating", "食事"),
        ("Ambulating", "移動、歩行"),
        ("Toileting", "排泄"),
        ("Hygiene", "衛生、入浴状況"),
    ]
    shaft_rows = [
        ("Shopping", "買い物"),
        ("Housework", "家事"),
        ("Accounting", "金銭管理"),
        ("Food preparation", "食事の準備"),
        ("Transportation", "交通機関の利用"),
    ]

    right_table = [
        _make_horiz_line(30, "DEATH (ADLを見る)", x=440, y=190, width=350, height=20),
    ]
    order = 31
    for idx, (col1, col2) in enumerate(death_rows):
        y = 230 + idx * 40
        right_table.append(_make_horiz_line(order, col1, x=440, y=y, width=120))
        right_table.append(_make_horiz_line(order + 1, col2, x=600, y=y, width=190))
        order += 2

    right_table.append(
        _make_horiz_line(order, "SHAFT (IADLを見る)", x=440, y=430, width=350, height=20)
    )
    order += 1

    for idx, (col1, col2) in enumerate(shaft_rows):
        y = 470 + idx * 40
        right_table.append(_make_horiz_line(order, col1, x=440, y=y, width=140))
        right_table.append(_make_horiz_line(order + 1, col2, x=600, y=y, width=190))
        order += 2

    lines = header_and_lead + left_prose + right_table
    reordered = reorder_horizontal_page_lines(lines, page_w=page_w, page_h=page_h)
    reordered_texts = [line.text for line in reordered]

    expected_right_texts = (
        ["DEATH (ADLを見る)"]
        + [cell for row in death_rows for cell in row]
        + ["SHAFT (IADLを見る)"]
        + [cell for row in shaft_rows for cell in row]
    )

    # 2カラムゾーンが分断されず「全幅リード文 → 左本文10行全部 → 右表全部」の順に出力されること
    assert reordered_texts[:2] == [
        "高齢者における生活機能評価の指標",
        "日常の生活動作を確認する際には、簡潔な語呂合わせを用いて全体像を把握する。",
    ]
    assert reordered_texts[2:12] == left_prose_texts
    assert reordered_texts[12:] == expected_right_texts


def test_table_subheader_shaft_plain_body_protected(tmp_path: Path):
    """
    右表内サブヘッダ「SHAFT (IADLを見る)」が TYPE="本文"（非太字・非キャプション）
    として入力されても、表直前の独立行として保護され、前後の本文に吸収されないことを検証する。
    """
    xml_page = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1000" HEIGHT="1200">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="タイトル本文" X="60" Y="50" WIDTH="880" HEIGHT="30" ORDER="1" STRING="高齢者における生活機能評価の指標"/>
      <LINE TYPE="本文" X="60" Y="105" WIDTH="860" HEIGHT="18" ORDER="2" STRING="日常の生活動作を確認する際には、簡潔な語呂合わせを用いて全体像を把握する。"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="本文" X="60" Y="190" WIDTH="360" HEIGHT="18" ORDER="3" STRING="外来や在宅医療の現場では、病状の把握だけでなく"/>
      <LINE TYPE="本文" X="60" Y="222" WIDTH="360" HEIGHT="18" ORDER="4" STRING="日々の暮らしの自立度を確認することが欠かせない。"/>
      <LINE TYPE="本文" X="60" Y="254" WIDTH="360" HEIGHT="18" ORDER="5" STRING="特に高齢の患者では、疾患の進行や環境の変化により"/>
      <LINE TYPE="本文" X="60" Y="286" WIDTH="360" HEIGHT="18" ORDER="6" STRING="身の回りの動作が少しずつ難しくなることがある。"/>
      <LINE TYPE="本文" X="60" Y="318" WIDTH="360" HEIGHT="18" ORDER="7" STRING="家族からの聞き取りとあわせて客観的な指標を用いると、"/>
      <LINE TYPE="本文" X="60" Y="350" WIDTH="360" HEIGHT="18" ORDER="8" STRING="支援が必要な領域を漏れなく整理しやすくなる。"/>
      <LINE TYPE="本文" X="60" Y="382" WIDTH="360" HEIGHT="18" ORDER="9" STRING="基本的な身の回り動作を確認する際には、英語の頭文字を"/>
      <LINE TYPE="本文" X="60" Y="414" WIDTH="360" HEIGHT="18" ORDER="10" STRING="組み合わせた覚えやすい語呂合わせが広く使われている。"/>
      <LINE TYPE="本文" X="60" Y="446" WIDTH="360" HEIGHT="18" ORDER="11" STRING="加齢や体調の変化によって身の回りの清潔を保てな"/>
      <LINE TYPE="本文" X="60" Y="478" WIDTH="360" HEIGHT="18" ORDER="12" STRING="い状態が続く場合は、生活全体の支援を検討する。"/>
    </TEXTBLOCK>
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="本文" X="440" Y="190" WIDTH="350" HEIGHT="18" ORDER="13" STRING="DEATH (ADLを見る)"/>
      <LINE TYPE="本文" X="440" Y="230" WIDTH="120" HEIGHT="18" ORDER="14" STRING="Dressing"/>
      <LINE TYPE="本文" X="600" Y="230" WIDTH="190" HEIGHT="18" ORDER="15" STRING="着替え"/>
      <LINE TYPE="本文" X="440" Y="270" WIDTH="120" HEIGHT="18" ORDER="16" STRING="Eating"/>
      <LINE TYPE="本文" X="600" Y="270" WIDTH="190" HEIGHT="18" ORDER="17" STRING="食事"/>
      <LINE TYPE="本文" X="440" Y="310" WIDTH="120" HEIGHT="18" ORDER="18" STRING="Ambulating"/>
      <LINE TYPE="本文" X="600" Y="310" WIDTH="190" HEIGHT="18" ORDER="19" STRING="移動、歩行"/>
      <LINE TYPE="本文" X="440" Y="350" WIDTH="120" HEIGHT="18" ORDER="20" STRING="Toileting"/>
      <LINE TYPE="本文" X="600" Y="350" WIDTH="190" HEIGHT="18" ORDER="21" STRING="排泄"/>
      <LINE TYPE="本文" X="440" Y="390" WIDTH="120" HEIGHT="18" ORDER="22" STRING="Hygiene"/>
      <LINE TYPE="本文" X="600" Y="390" WIDTH="190" HEIGHT="18" ORDER="23" STRING="衛生、入浴状況"/>
      <LINE TYPE="本文" X="440" Y="430" WIDTH="350" HEIGHT="18" ORDER="24" STRING="SHAFT (IADLを見る)"/>
      <LINE TYPE="本文" X="440" Y="470" WIDTH="140" HEIGHT="18" ORDER="25" STRING="Shopping"/>
      <LINE TYPE="本文" X="600" Y="470" WIDTH="190" HEIGHT="18" ORDER="26" STRING="買い物"/>
      <LINE TYPE="本文" X="440" Y="510" WIDTH="140" HEIGHT="18" ORDER="27" STRING="Housework"/>
      <LINE TYPE="本文" X="600" Y="510" WIDTH="190" HEIGHT="18" ORDER="28" STRING="家事"/>
      <LINE TYPE="本文" X="440" Y="550" WIDTH="140" HEIGHT="18" ORDER="29" STRING="Accounting"/>
      <LINE TYPE="本文" X="600" Y="550" WIDTH="190" HEIGHT="18" ORDER="30" STRING="金銭管理"/>
      <LINE TYPE="本文" X="440" Y="590" WIDTH="140" HEIGHT="18" ORDER="31" STRING="Food preparation"/>
      <LINE TYPE="本文" X="600" Y="590" WIDTH="190" HEIGHT="18" ORDER="32" STRING="食事の準備"/>
      <LINE TYPE="本文" X="440" Y="630" WIDTH="140" HEIGHT="18" ORDER="33" STRING="Transportation"/>
      <LINE TYPE="本文" X="600" Y="630" WIDTH="190" HEIGHT="18" ORDER="34" STRING="交通機関の利用"/>
    </TEXTBLOCK>
  </PAGE>
</OCRDATASET>"""

    (tmp_path / "page_0001.xml").write_text(xml_page, encoding="utf-8")
    md = build_structured_markdown(str(tmp_path), image_dir=None)

    lines = [line.strip() for line in md.splitlines() if line.strip()]
    assert "**SHAFT (IADLを見る)**" in lines
    assert "> **SHAFT (IADLを見る)**" not in lines
    assert "> SHAFT (IADLを見る)" not in lines
    assert "清潔を保てない" in md
    assert "| Shopping" in md
    assert md.index("Hygiene") < md.index("**SHAFT (IADLを見る)**") < md.index("| Shopping")


@pytest.mark.parametrize("protruding_width", [422, 418])
def test_composite_layout_bbox_touch_and_micro_overlap(protruding_width: int):
    """
    左本文10行のうち一部行の右端 (x + width) が右2列表の左端 (x=480) と
    2px 重複 (gap=-2px: width=422) または 2px 近接 (gap=2px: width=418) している混在レイアウトで、
    1. reorder_horizontal_page_lines が全幅リード文 → 左本文10行 → 右表全部の順に分離すること
    2. detect_and_format_tables_in_page 単体でも左本文カラムが表に混入せず右2列表のみ抽出されること
    を検証する。
    """
    page_w, page_h = 1000, 1200

    # 上部：全幅見出し＋全幅リード文
    header_and_lead = [
        _make_horiz_line(
            1,
            "高齢者における生活機能評価の指標",
            x=60,
            y=50,
            width=880,
            height=30,
            line_type="タイトル本文",
            heading_level=2,
        ),
        _make_horiz_line(
            2,
            "日常の生活動作を確認する際には、簡潔な語呂合わせを用いて全体像を把握する。",
            x=60,
            y=105,
            width=860,
        ),
    ]

    # 左本文10行：通常行は x=60, width=410（右端=470）、一部行のみ右端が 482 (gap=-2px) または 478 (gap=2px)
    left_prose_texts = [
        "外来や在宅医療の現場では、病状の把握だけでなく",
        "日々の暮らしの自立度を確認することが欠かせない。",
        "特に高齢の患者では、疾患の進行や環境の変化により",
        "身の回りの動作が少しずつ難しくなることがある。",
        "家族からの聞き取りとあわせて客観的な指標を用いると、",
        "支援が必要な領域を漏れなく整理しやすくなる。",
        "基本的な身の回り動作を確認する際には、英語の頭文字を",
        "組み合わせた覚えやすい語呂合わせが広く使われている。",
        "それぞれの項目を順番に確認していくことで、",
        "生活上の変化を早期に見つけやすくなる。",
    ]
    left_prose = [
        _make_horiz_line(
            10 + i,
            text,
            x=60,
            y=190 + i * 32,
            width=protruding_width if i in (2, 7) else 410,
        )
        for i, text in enumerate(left_prose_texts)
    ]

    # 右2列表：左端 x=480（1列目右端=600、2列目 x=640 で列間ギャップ 40px）
    table_rows = [
        ("Dressing", "着替え"),
        ("Eating", "食事"),
        ("Ambulating", "移動、歩行"),
        ("Toileting", "排泄"),
        ("Hygiene", "衛生、入浴状況"),
    ]
    right_table_col1 = [
        _make_horiz_line(
            30 + idx,
            col1,
            x=480,
            y=190 + idx * 44,
            width=120,
        )
        for idx, (col1, _) in enumerate(table_rows)
    ]
    right_table_col2 = [
        _make_horiz_line(
            40 + idx,
            col2,
            x=640,
            y=190 + idx * 44,
            width=260,
        )
        for idx, (_, col2) in enumerate(table_rows)
    ]

    lines = header_and_lead + left_prose + right_table_col1 + right_table_col2

    # 1. reorder_horizontal_page_lines が全幅リード文 → 左本文10行 → 右表全部に分離すること
    reordered = reorder_horizontal_page_lines(lines, page_w=page_w, page_h=page_h)
    reordered_texts = [line.text for line in reordered]
    expected_right_texts = [cell for pair in table_rows for cell in pair]

    assert reordered_texts[:2] == [
        "高齢者における生活機能評価の指標",
        "日常の生活動作を確認する際には、簡潔な語呂合わせを用いて全体像を把握する。",
    ]
    assert reordered_texts[2:12] == left_prose_texts
    assert reordered_texts[12:] == expected_right_texts

    # 2. detect_and_format_tables_in_page 単体でも左本文が表に混入せず右2列表のみ抽出されること
    result_direct = detect_and_format_tables_in_page(
        lines, page_w=page_w, page_h=page_h, baseline_thickness=18.0
    )
    table_blocks = [r.table_markdown for r in result_direct if r.table_markdown]
    assert len(table_blocks) == 1

    table_md = table_blocks[0]
    for prose_line in left_prose_texts:
        assert prose_line not in table_md

    plain_texts = [r.text for r in result_direct if not r.table_markdown]
    for prose_line in left_prose_texts:
        assert prose_line in plain_texts

    md_lines = table_md.splitlines()
    assert len(md_lines) == 6  # ヘッダ扱い先頭行 + 区切り線 + データ4行
    assert all(line.count("|") == 3 for line in md_lines)
    data_lines = [md_lines[0], *md_lines[2:]]
    for line, expected_pair in zip(data_lines, table_rows, strict=True):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells == list(expected_pair)


def test_horizontal_two_column_key_description_table_not_rejected():
    """
    横長ページにおいて、左列が短い項目名・右列が長めの説明文で構成され、
    かつセル間ギャップが狭い（10px）4行×2列の表が、見開き2段組と誤認されて
    棄却されることなく、正しい4行×2列の GFM テーブルとして出力されることを検証する。
    """
    page_w = 900
    page_h = 240
    rows = [
        ("切迫性尿失禁", "急に強い尿意が起こり、トイレまで我慢できずに漏れてしまう状態。"),
        ("腹圧性尿失禁", "咳やくしゃみ、重い物を持ち上げた際にお腹に力が入って漏れる状態。"),
        ("溢流性尿失禁", "自分で尿を出したいのに出せず、膀胱に溜まった尿が少しずつ漏れ出る。"),
        ("機能性尿失禁", "排尿機能は正常だが、身体機能や認知症などの影響で間に合わない状態。"),
    ]

    lines = []
    for idx, (term, desc) in enumerate(rows):
        y = 30 + idx * 45
        # 左列（短い項目名、右端=150）
        lines.append(_make_horiz_line(idx * 2 + 1, term, x=40, y=y, width=110, height=18))
        # 右列（説明文、左端=160 でセル間ギャップ 10px）
        lines.append(_make_horiz_line(idx * 2 + 2, desc, x=160, y=y, width=700, height=18))

    result = detect_and_format_tables_in_page(
        lines, page_w=page_w, page_h=page_h, baseline_thickness=18.0
    )
    table_blocks = [r.table_markdown for r in result if r.table_markdown]
    assert len(table_blocks) == 1

    md_lines = table_blocks[0].splitlines()
    assert len(md_lines) == 5  # 先頭行 + 区切り行 + データ3行
    assert all(line.count("|") == 3 for line in md_lines)

    data_lines = [md_lines[0], *md_lines[2:]]
    for line, expected_pair in zip(data_lines, rows, strict=True):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells == list(expected_pair)


@pytest.mark.parametrize("gap_px", [0, -2])
def test_horizontal_two_column_key_description_table_zero_gap_and_height_diff(gap_px: int):
    """
    横長ページにおいて、左列（青枠想定）の縦幅が右列より大きく cy が 10px ズレており、
    かつ左列右端が右列左端と 0px 接触または 2px 重複している「表1 尿失禁の種類」（4行×2列）を
    baseline_thickness=24.0 で detect_and_format_tables_in_page に渡した際、
    4行×2列の GFM テーブルとして正しく検出・整形されることを検証する。
    """
    page_w = 1000
    page_h = 400
    rows = [
        ("切迫性尿失禁", "急に強い尿意が起こり、トイレまで我慢できずに漏れてしまう状態。"),
        ("腹圧性尿失禁", "咳やくしゃみ、重い物を持ち上げた際にお腹に力が入って漏れる状態。"),
        ("溢流性尿失禁", "自分で尿を出したいのに出せず、膀胱に溜まった尿が少しずつ漏れ出る。"),
        ("機能性尿失禁", "排尿機能は正常だが、身体機能や認知症などの影響で間に合わない状態。"),
    ]

    lines = []
    for idx, (term, desc) in enumerate(rows):
        y_base = 40 + idx * 70
        # 左列（青枠想定で縦幅が大きく、右端=220、cy = y_base + 32）
        lines.append(_make_horiz_line(idx * 2 + 1, term, x=40, y=y_base, width=180, height=64))
        # 右列（左端=220+gap_px で 0px 接触または 2px 重複、cy = y_base + 22 で左列と 10px ズレ）
        lines.append(
            _make_horiz_line(
                idx * 2 + 2,
                desc,
                x=220 + gap_px,
                y=y_base + 10,
                width=720,
                height=24,
            )
        )

    result = detect_and_format_tables_in_page(
        lines, page_w=page_w, page_h=page_h, baseline_thickness=24.0
    )
    table_blocks = [r.table_markdown for r in result if r.table_markdown]
    assert len(table_blocks) == 1

    md_lines = table_blocks[0].splitlines()
    assert len(md_lines) == 5  # 先頭行 + 区切り行 + データ3行
    assert all(line.count("|") == 3 for line in md_lines)

    data_lines = [md_lines[0], *md_lines[2:]]
    for line, expected_pair in zip(data_lines, rows, strict=True):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells == list(expected_pair)


def test_equation_block_suppression_prose_guard_and_number_absorption(tmp_path: Path):
    """
    block_eqn / block_cfm 連携の以下 3 機能をまとめて検証する:
    1. 数式ブロック上の二重検出・文字化け <LINE> が本文から抑止され、![数式 (2.3)] として出力されること。
    2. 同一 Y 帯右端の孤立式番号 "(2.3)" が本文に孤立せず caption_hint へ吸収されること。
    3. 高信頼度な日本語散文に対する block_eqn 誤爆がガードされ、数式ブロックが棄却されて本文が維持されること。
    """
    from PIL import Image, ImageDraw

    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    assets_dir = tmp_path / "assets"
    img_dir.mkdir()
    ocr_dir.mkdir()

    page_img = Image.new("RGB", (1000, 900), color=(255, 255, 255))
    draw = ImageDraw.Draw(page_img)
    # 真の数式領域に描画
    draw.rectangle([200, 210, 620, 270], fill=(20, 20, 20))
    # 誤爆対象（日本語散文）領域にも描画
    draw.rectangle([80, 420, 760, 460], fill=(30, 30, 30))
    page_img.save(str(img_dir / "page_0001.png"))

    xml_content = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1000" HEIGHT="900">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="本文" X="80" Y="80" WIDTH="700" HEIGHT="30" CONF="0.95" ORDER="1" STRING="次の関係式が成り立つことが知られている。"/>
      <LINE TYPE="本文" X="210" Y="220" WIDTH="400" HEIGHT="40" CONF="0.42" ORDER="2" STRING="∫x2dx=F(x)文字化け"/>
      <LINE TYPE="本文" X="820" Y="225" WIDTH="70" HEIGHT="30" CONF="0.92" ORDER="3" STRING="(2.3)"/>
      <LINE TYPE="本文" X="80" Y="420" WIDTH="680" HEIGHT="32" CONF="0.93" ORDER="4" STRING="これは通常の日本語の文章であり、数式ではありません。"/>
    </TEXTBLOCK>
    <BLOCK TYPE="数式" X="200" Y="205" WIDTH="430" HEIGHT="75" CONF="0.86"/>
    <BLOCK TYPE="数式" X="75" Y="415" WIDTH="690" HEIGHT="42" CONF="0.55"/>
  </PAGE>
</OCRDATASET>"""
    (ocr_dir / "page_0001.xml").write_text(xml_content, encoding="utf-8")

    md = build_structured_markdown(
        output_dir=str(ocr_dir),
        image_dir=str(img_dir),
        extract_figures=True,
        assets_dir=str(assets_dir),
    )

    # 1. 真の数式上の文字化け行が抑止され、式番号 (2.3) を吸収した画像記法が出力されること
    assert "∫x2dx=F(x)文字化け" not in md
    assert "![数式 (2.3)](" in md

    # 2. 孤立式番号 "(2.3)" が単独行として本文に漏れていないこと
    assert "\n(2.3)\n" not in f"\n{md}\n"

    # 3. 日本語散文誤爆ガードにより、通常日本語文は維持され、2つ目の数式画像が誤生成されないこと
    assert "これは通常の日本語の文章であり、数式ではありません。" in md
    assert md.count("![数式") == 1


def test_pdf_builder_equation_low_conf_suppressed_and_high_conf_kept(tmp_path: Path):
    """
    pdf_builder.py の透明テキスト層フィルタで、
    block_eqn 上の低信頼度（文字化け）行は抑止され、高信頼度な単純式は検索性維持のため残ることを検証する。
    """
    from PIL import Image
    from pypdf import PdfReader
    from kkocr.pdf_builder import build_searchable_pdf

    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    img_dir.mkdir()
    ocr_dir.mkdir()

    Image.new("RGB", (800, 600), color=(255, 255, 255)).save(str(img_dir / "page_0001.png"))
    (ocr_dir / "page_0001.xml").write_text(
        """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="800" HEIGHT="600">
    <TEXTBLOCK CONF="0.95">
      <LINE TYPE="本文" X="60" Y="60" WIDTH="400" HEIGHT="28" CONF="0.96" ORDER="1" STRING="エネルギーの式を以下に示す。"/>
      <LINE TYPE="本文" X="120" Y="160" WIDTH="260" HEIGHT="36" CONF="0.45" ORDER="2" STRING="GARBAGE_EQ_LOW_CONF"/>
      <LINE TYPE="本文" X="120" Y="300" WIDTH="220" HEIGHT="36" CONF="0.91" ORDER="3" STRING="E=mc2"/>
    </TEXTBLOCK>
    <BLOCK TYPE="数式" X="110" Y="150" WIDTH="280" HEIGHT="56" CONF="0.85"/>
    <BLOCK TYPE="数式" X="110" Y="290" WIDTH="240" HEIGHT="56" CONF="0.85"/>
  </PAGE>
</OCRDATASET>""",
        encoding="utf-8",
    )

    out_pdf = str(tmp_path / "out.pdf")
    build_searchable_pdf(
        image_dir=str(img_dir),
        ocr_dir=str(ocr_dir),
        output_pdf_path=out_pdf,
        enable_traceability=False,
        enable_pdf_protection=False,
        show_qr_stamp=False,
    )

    reader = PdfReader(out_pdf)
    extracted = reader.pages[0].extract_text() or ""
    assert "エネルギーの式を以下に示す。" in extracted
    assert "GARBAGE_EQ_LOW_CONF" not in extracted
    assert "E=mc2" in extracted


def test_page_layout_blocks_and_image_context_contract(tmp_path: Path):
    """
    PageLayoutBlocks / 後方互換 extract_layout_blocks_and_line_mapping /
    PageImageContext の遅延キャッシュと解放 / StructuredLine.is_visual_region を検証する。
    """
    import xml.etree.ElementTree as ET
    from PIL import Image
    from kkocr.md_layout_utils import (
        PageImageContext,
        extract_layout_blocks_and_line_mapping,
        extract_page_layout_blocks,
    )
    from kkocr.region_extractor import ExtractedVisualRegion

    page_xml = ET.fromstring(
        """<PAGE WIDTH="1000" HEIGHT="1200">
  <BLOCK TYPE="ノンブル" X="10" Y="1150" WIDTH="40" HEIGHT="20" CONF="0.9"/>
  <BLOCK TYPE="柱" X="10" Y="10" WIDTH="200" HEIGHT="20" CONF="0.9"/>
  <BLOCK TYPE="表組" X="50" Y="100" WIDTH="400" HEIGHT="200" CONF="0.85"/>
  <BLOCK TYPE="数式" X="50" Y="350" WIDTH="200" HEIGHT="50" CONF="0.80"/>
  <BLOCK TYPE="数式" X="50" Y="420" WIDTH="10" HEIGHT="10" CONF="0.90"/>
  <BLOCK TYPE="図版" X="50" Y="500" WIDTH="300" HEIGHT="200" CONF="0.75"/>
</PAGE>"""
    )
    blocks = extract_page_layout_blocks(page_xml, is_toc_candidate=False)
    assert len(blocks.strict_exclusion_rects) == 1
    assert len(blocks.header_exclusion_rects) == 1
    assert len(blocks.table_blocks) == 1
    assert len(blocks.equation_blocks) == 1  # 10x10px は最小サイズ16x16未満で除外
    assert len(blocks.figure_blocks) == 1

    # 3要素タプル後方互換ラッパーの一致検証
    strict_r, header_r, line_map = extract_layout_blocks_and_line_mapping(
        page_xml, is_toc_candidate=False
    )
    assert strict_r == blocks.strict_exclusion_rects
    assert header_r == blocks.header_exclusion_rects
    assert line_map == blocks.line_to_tb

    # PageImageContext の遅延生成キャッシュ & close 解放検証
    img_path = str(tmp_path / "sample.png")
    Image.new("RGB", (120, 80), color=(255, 255, 255)).save(img_path)
    ctx = PageImageContext(img_path)
    assert ctx._ink_map is None and ctx._bgr is None and ctx._gray is None
    ink1 = ctx.ink_map
    ink2 = ctx.ink_map
    assert ink1 is not None and ink1 is ink2
    bgr1 = ctx.bgr
    gray1 = ctx.gray
    assert bgr1 is not None and bgr1.shape == (80, 120, 3)
    assert gray1 is not None and gray1.shape == (80, 120)
    ctx.close()
    assert ctx._pil_rgb is None and ctx._ink_map is None and ctx._bgr is None and ctx._gray is None

    # StructuredLine.is_visual_region 検証
    reg = ExtractedVisualRegion(page_idx=1, x=10, y=20, width=100, height=50, kind="equation")
    v_line = StructuredLine(
        page_idx=1, order=1, text="", line_type="非テキスト", x=10, y=20, width=100, height=50, visual_region=reg
    )
    assert v_line.is_visual_region is True
    t_line = StructuredLine(
        page_idx=1, order=2, text="本文", line_type="本文", x=10, y=80, width=100, height=20
    )
    assert t_line.is_visual_region is False


@pytest.mark.parametrize("use_column_ids", [False, True])
def test_portrait_two_column_wrapped_prose_not_misdetected_as_table(use_column_ids: bool):
    """
    縦長ページにおける2カラム（左右段組）の折り返し文章は、1行あたりの文字数が短く
    行末の句点率が低くても、表として誤認されないことを検証する。
    """
    left_texts = [
        "まず確認したいのは、生成された曲が既存の楽曲と",
        "よく似ていないかという点です。音楽にも著作権があ",
        "ります。例えば、特徴的なメロディーや楽曲の具体的",
        "な表現が既存曲とよく似ていて、その既存曲に依拠し",
        "てつくられたと評価される場合には、著作権侵害とな",
        "る可能性があります。",
    ]
    right_texts = [
        "一方で、「明るいピアノ曲」「ゆったりしたジャズ風",
        "のBGM」といった一般的な特徴を指定しただけで、実",
        "際にも既存の楽曲と具体的に類似していない音楽が生",
        "成されたのであれば、通常は著作権侵害の問題を生じ",
        "ないでしょう。",
        "もちろん、すべての既存曲との類似性を網羅的に確認",
    ]

    lines = []
    order = 1
    for i, (lt, rt) in enumerate(zip(left_texts, right_texts)):
        y = 200 + i * 32
        l_line = _make_horiz_line(order, lt, x=60, y=y, width=410, height=18)
        order += 1
        r_line = _make_horiz_line(order, rt, x=530, y=y, width=410, height=18)
        order += 1
        if use_column_ids:
            l_line.column_id = 1
            r_line.column_id = 2
        lines.extend([l_line, r_line])

    result = detect_and_format_tables_in_page(
        lines, page_w=1000, page_h=1400, baseline_thickness=18.0
    )
    assert len(result) == len(lines)
    assert all(not l.table_markdown for l in result)


def test_promote_peer_row_headings_for_horizontal_cards():
    """同一 Y 帯に並ぶ並列カード見出しのうち一部だけ本文扱いの行も同じ見出しレベルへ昇格すること"""
    from kkocr.markdown_builder import _promote_peer_row_headings

    h1 = _make_horiz_line(1, "①AI・ロボット活用", x=60, y=699, width=120, height=14)
    h1.heading_level = 3
    h2 = _make_horiz_line(2, "②働き方の多様化", x=227, y=698, width=121, height=15)
    h2.heading_level = 2
    h3 = _make_horiz_line(3, "③共生社会の実現", x=382, y=699, width=122, height=14)
    body = _make_horiz_line(4, "高齢者、外国人、障害の", x=379, y=725, width=129, height=11)
    h4 = _make_horiz_line(5, "④制度の改革", x=552, y=698, width=93, height=15)
    h4.heading_level = 2

    lines = [h1, h2, h3, body, h4]
    _promote_peer_row_headings(lines, baseline_thickness=11.0)

    assert h3.heading_level == 3
    assert h3.starts_new_para is True
    assert h3.ends_para is True
    assert body.heading_level == 0


def test_filter_text_covered_figure_regions_removes_duplicate_text_cards():
    """OCRテキストで構造化済みのカード図版は除外し、写真・アイコン・グラフ等は保持すること"""
    from kkocr.markdown_builder import _filter_text_covered_figure_regions
    from kkocr.region_extractor import ExtractedVisualRegion

    card_lines = [
        _make_horiz_line(1, "身体的負担の増加", x=80, y=110, width=160, height=16),
        _make_horiz_line(2, "高齢者が高齢者を介護するため、", x=70, y=140, width=180, height=12),
        _make_horiz_line(3, "移動補助や入浴介助などで大きな", x=70, y=158, width=180, height=12),
        _make_horiz_line(4, "身体的負担がかかります。", x=70, y=176, width=150, height=12),
    ]
    # カード全体を重複検出した図版（除外対象）
    dup_card = ExtractedVisualRegion(
        page_idx=1, x=60, y=100, width=210, height=120, kind="figure", image_path="assets/card.png"
    )
    # テキストを含まないアイコン（保持対象）
    icon_fig = ExtractedVisualRegion(
        page_idx=1, x=500, y=120, width=60, height=60, kind="figure", image_path="assets/icon.png"
    )
    # kind="chart" のグラフ（テキストを含んでも保持対象）
    chart_fig = ExtractedVisualRegion(
        page_idx=1, x=60, y=100, width=210, height=120, kind="chart", image_path="assets/chart.png"
    )

    kept = _filter_text_covered_figure_regions(card_lines, [dup_card, icon_fig, chart_fig])
    assert [r.image_path for r in kept] == ["assets/icon.png", "assets/chart.png"]




