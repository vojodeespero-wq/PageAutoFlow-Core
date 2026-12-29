"""
多段組・読み順復元エンジン (H-XYCut++ / md_reading_order.py) および
カラム単位段落境界・非テキスト領域カラム挿入連携のテストスイート。
"""
from pathlib import Path
from typing import List

from PIL import Image, ImageDraw

from kkocr.builders.markdown_assembler import MarkdownDocumentAssembler
from kkocr.markdown_builder import build_structured_markdown
from kkocr.md_layout_utils import StructuredLine, XmlLayoutBlock
from kkocr.md_reading_order import assign_regions_to_columns, reorder_page_lines
from kkocr.region_extractor import ExtractedVisualRegion


def _hline(
    order: int,
    text: str,
    x: int,
    y: int,
    width: int,
    height: int = 18,
    line_type: str = "本文",
    heading_level: int = 0,
    textblock_id: int = -1,
    conf: float = 0.95,
) -> StructuredLine:
    """テスト用の横書き StructuredLine を生成する。"""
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
        first_ink_pos=x,
        heading_level=heading_level,
        textblock_id=textblock_id,
        conf=conf,
    )


def _vline(
    order: int,
    text: str,
    x: int,
    y: int,
    width: int = 24,
    height: int = 320,
    line_type: str = "本文",
    textblock_id: int = -1,
) -> StructuredLine:
    """テスト用の縦書き StructuredLine を生成する。"""
    return StructuredLine(
        page_idx=1,
        order=order,
        text=text,
        line_type=line_type,
        x=x,
        y=y,
        width=width,
        height=height,
        is_vertical=True,
        first_ink_pos=y,
        textblock_id=textblock_id,
    )


def test_three_column_horizontal_reading_order():
    """3段組（横書き・行順が横串に乱れた入力）を左段→中段→右段の論理順に復元し、各行へカラムIDを付与できること。"""
    page_w, page_h = 1200, 1500
    col1_texts = [
        "第1段の1行目では全体の導入として背景を説明する。",
        "第1段の2行目では従来の課題を整理している。",
        "第1段の3行目では新しい手法の必要性を述べる。",
        "第1段の4行目で第1段のまとめを記述している。",
    ]
    col2_texts = [
        "第2段の1行目では提案手法の仕組みを詳しく解説する。",
        "第2段の2行目では射影ヒストグラムの計算を示す。",
        "第2段の3行目では表領域の保護機構について説明する。",
        "第2段の4行目で第2段の説明を締めくくっている。",
    ]
    col3_texts = [
        "第3段の1行目では評価実験の結果を報告している。",
        "第3段の2行目では処理速度とメモリ使用量を比較する。",
        "第3段の3行目では実データでの安定性を確認した。",
        "第3段の4行目で今後の展望を述べて終了する。",
    ]

    # 壊れた横串入力（行ごとに Col1, Col2, Col3 を交互配置）
    lines: List[StructuredLine] = []
    order = 1
    for i in range(4):
        y = 120 + i * 34
        lines.append(_hline(order, col1_texts[i], x=60, y=y, width=320))
        lines.append(_hline(order + 1, col2_texts[i], x=440, y=y, width=320))
        lines.append(_hline(order + 2, col3_texts[i], x=820, y=y, width=320))
        order += 3

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=False)
    assert [l.text for l in reordered] == col1_texts + col2_texts + col3_texts

    # 3つの異なる column_id と有効な column_bbox が付与されていること
    col_ids = [l.column_id for l in reordered]
    assert len(set(col_ids[:4])) == 1
    assert len(set(col_ids[4:8])) == 1
    assert len(set(col_ids[8:12])) == 1
    assert len({col_ids[0], col_ids[4], col_ids[8]}) == 3
    assert all(l.column_bbox is not None for l in reordered)


def test_left_two_column_spanning_heading_with_three_columns():
    """全幅大見出し＋左2段抜き見出し＋3段組で、見出しが重複カラムの直前へ正確に再挿入されること。"""
    page_w, page_h = 1200, 1500
    full_title = _hline(
        10,
        "特集：最新の組版解析アルゴリズム",
        x=60,
        y=40,
        width=1080,
        height=30,
        line_type="タイトル本文",
        heading_level=1,
    )
    # 左2段（Col1 + Col2）を跨ぐ段抜き見出し（同Y帯に右の Col3 が並走）
    left_span_heading = _hline(
        11,
        "多段組と段抜き見出しを両立する階層マスク設計",
        x=60,
        y=120,
        width=700,
        height=24,
        line_type="タイトル本文",
        heading_level=2,
    )
    col1_texts = [
        "左1段目の1行目は段抜き見出しの直下から始まる。",
        "左1段目の2行目では基本構成について説明する。",
        "左1段目の3行目で導入部の記述を完了させる。",
    ]
    col2_texts = [
        "中央2段目の1行目ではアルゴリズムの詳細を述べる。",
        "中央2段目の2行目では再挿入の幾何条件を示す。",
        "中央2段目の3行目で中段の説明を締めくくる。",
    ]
    col3_texts = [
        "右3段目の1行目はページ上端付近から独立して始まる。",
        "右3段目の2行目では別トピックの補足解説を記す。",
        "右3段目の3行目では運用上の注意点をまとめている。",
        "右3段目の4行目で右端コラムの記述を終える。",
    ]

    lines: List[StructuredLine] = []
    # 意図的に順序を崩して入力
    for i, t in enumerate(col3_texts):
        lines.append(_hline(1 + i, t, x=820, y=120 + i * 36, width=320))
    for i in range(3):
        lines.append(_hline(20 + i * 2, col2_texts[i], x=440, y=180 + i * 36, width=320))
        lines.append(_hline(21 + i * 2, col1_texts[i], x=60, y=180 + i * 36, width=320))
    lines.extend([left_span_heading, full_title])

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=False)
    assert [l.text for l in reordered] == (
        [full_title.text, left_span_heading.text] + col1_texts + col2_texts + col3_texts
    )


def test_nested_top_two_columns_bottom_three_columns():
    """上2段＋下3段の入れ子レイアウトが Y カット優先により正しく復元されること。"""
    page_w, page_h = 1200, 1600
    upper_left = [
        "上段左の1行目では概要と目的を簡潔に紹介する。",
        "上段左の2行目では対象となる文書形式を挙げている。",
        "上段左の3行目で上段左カラムの内容を終える。",
    ]
    upper_right = [
        "上段右の1行目では従来方式の課題を整理している。",
        "上段右の2行目では入れ子構造での崩れを指摘する。",
        "上段右の3行目で上段右カラムの内容を終える。",
    ]
    lower_c1 = [
        "下段1列目の1行目は新しい3段組領域の先頭である。",
        "下段1列目の2行目では特徴1を具体的に述べている。",
        "下段1列目の3行目で下段1列目を終了する。",
    ]
    lower_c2 = [
        "下段2列目の1行目では特徴2の動作原理を解説する。",
        "下段2列目の2行目では計算量の評価結果を示す。",
        "下段2列目の3行目で下段2列目を終了する。",
    ]
    lower_c3 = [
        "下段3列目の1行目では特徴3の応用例を挙げている。",
        "下段3列目の2行目では拡張性について言及する。",
        "下段3列目の3行目で下段3列目を終了する。",
    ]

    lines: List[StructuredLine] = []
    order = 1
    # 上2段 (y = 80..170)
    for i in range(3):
        y = 80 + i * 34
        lines.append(_hline(order, upper_right[i], x=620, y=y, width=500))
        lines.append(_hline(order + 1, upper_left[i], x=60, y=y, width=500))
        order += 2

    # 大きな水平ギャップ (y=170 -> y=270: 100px) の後に下3段 (y = 270..360)
    for i in range(3):
        y = 270 + i * 34
        lines.append(_hline(order, lower_c3[i], x=820, y=y, width=300))
        lines.append(_hline(order + 1, lower_c1[i], x=60, y=y, width=300))
        lines.append(_hline(order + 2, lower_c2[i], x=440, y=y, width=300))
        order += 3

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=False)
    assert [l.text for l in reordered] == (
        upper_left + upper_right + lower_c1 + lower_c2 + lower_c3
    )


def test_asymmetric_20_80_sidebar_layout():
    """
    全幅見出し＋20%左サイドバー＋80%右本文の非対称レイアウトで、
    幅が領域の 55% を超える右本文が Pre-Mask へ誤昇格せず「見出し → サイドバー → 右本文」に並ぶこと。
    """
    page_w, page_h = 1000, 1200
    title = _hline(
        1,
        "システム管理ガイド：環境設定と運用手順",
        x=40,
        y=40,
        width=920,
        height=28,
        line_type="タイトル本文",
        heading_level=1,
    )
    # 20% サイドバー (x=40..220, width=180)
    sidebar_texts = [
        "【補足メモ】",
        "設定ファイルはUTF-8で保存する。",
        "再起動後に変更が反映される。",
        "権限不足に注意すること。",
    ]
    # 80% 右本文 (x=260..960, width=700 = ページ幅の 70% >= 55%)
    main_texts = [
        "本章では初期セットアップから日常運用までの標準的な手順を説明する。",
        "まず設定ファイルをエディタで開き、対象ディレクトリのパスを指定する。",
        "次にテストモードで動作を確認し、ログに警告が出ていないか点検する。",
        "問題がなければ本番プロファイルへ切り替え、定期実行を有効化する。",
        "最後にバックアップ先ストレージの空き容量を確認して作業を完了する。",
        "サイドバーが終わった下の行も引き続き右本文カラムに所属する必要がある。",
    ]

    lines: List[StructuredLine] = [title]
    order = 2
    for i, t in enumerate(main_texts):
        lines.append(_hline(order, t, x=260, y=130 + i * 34, width=700))
        order += 1
    for i, t in enumerate(sidebar_texts):
        lines.append(_hline(order, t, x=40, y=130 + i * 36, width=180))
        order += 1

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=False)
    assert [l.text for l in reordered] == [title.text] + sidebar_texts + main_texts


def test_spread_with_two_columns_per_page():
    """
    横書き見開き (2000x1200) の左右それぞれの片側ページが2段組になっており、
    さらに下部貫通バナーを持つ場合でも「左頁1段 → 左頁2段 → 右頁1段 → 右頁2段 → バナー」に復元されること。
    """
    page_w, page_h = 2000, 1200
    l1 = [
        "左ページ1段目の1行目では制度の概要を説明している。",
        "左ページ1段目の2行目では対象者の条件を記載する。",
        "左ページ1段目の3行目で左ページ1段目を終える。",
    ]
    l2 = [
        "左ページ2段目の1行目では申請窓口の案内を行う。",
        "左ページ2段目の2行目では必要書類の一覧を示す。",
        "左ページ2段目の3行目で左ページ2段目を終える。",
    ]
    r1 = [
        "右ページ1段目の1行目では給付金の計算方法を述べる。",
        "右ページ1段目の2行目では振込時期の目安を説明する。",
        "右ページ1段目の3行目で右ページ1段目を終える。",
    ]
    r2 = [
        "右ページ2段目の1行目ではよくある質問に回答する。",
        "右ページ2段目の2行目では問い合わせ先を案内する。",
        "右ページ2段目の3行目で右ページ2段目を終える。",
    ]
    banner_l = _hline(99, "お問い合わせは各区役所の窓口まで", x=100, y=1080, width=780)
    banner_r = _hline(98, "平日9時から17時まで受け付けています。", x=1080, y=1080, width=780)

    lines: List[StructuredLine] = []
    order = 1
    for i in range(3):
        y = 120 + i * 36
        # 意図的にバラバラの ORDER で投入
        lines.append(_hline(order, r2[i], x=1520, y=y, width=380))
        lines.append(_hline(order + 1, l2[i], x=520, y=y, width=380))
        lines.append(_hline(order + 2, r1[i], x=1060, y=y, width=380))
        lines.append(_hline(order + 3, l1[i], x=80, y=y, width=380))
        order += 4
    lines.extend([banner_r, banner_l])

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=False)
    assert [l.text for l in reordered] == (
        l1 + l2 + r1 + r2 + [banner_l.text, banner_r.text]
    )


def test_vertical_two_tier_upper_lower_reading_order():
    """
    縦書き上下2段組ページで、水平ガター検出により
    「上段（右→左）→ 下段（右→左）」の読み順へ復元されること。
    """
    page_w, page_h = 1000, 1400
    upper_texts = [
        "上段右端の1行目として物語の冒頭が始まる。",
        "上段中央の2行目で情景の描写が続いている。",
        "上段左端の3行目で上段の記述を締めくくる。",
    ]
    lower_texts = [
        "下段右端の1行目では登場人物の会話が始まる。",
        "下段中央の2行目で物語が次の局面へ展開する。",
        "下段左端の3行目でこのページの末尾に達する。",
    ]

    # 壊れた ORDER（下段と上段・左右が混在）
    lines = [
        _vline(1, lower_texts[2], x=200, y=760, width=26, height=480),
        _vline(2, upper_texts[1], x=500, y=100, width=26, height=480),
        _vline(3, lower_texts[0], x=800, y=760, width=26, height=480),
        _vline(4, upper_texts[0], x=800, y=100, width=26, height=480),
        _vline(5, lower_texts[1], x=500, y=760, width=26, height=480),
        _vline(6, upper_texts[2], x=200, y=100, width=26, height=480),
    ]

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=True)
    assert [l.text for l in reordered] == upper_texts + lower_texts
    # 上段と下段で異なる column_id が付与されていること
    assert len({l.column_id for l in reordered[:3]}) == 1
    assert len({l.column_id for l in reordered[3:]}) == 1
    assert reordered[0].column_id != reordered[3].column_id


def test_vertical_single_tier_monotonic_order_preserved():
    """
    縦書き単段で入力 ORDER が単調（右→左）な場合、
    現行の読み順が完全に不変のまま保持されること。
    """
    page_w, page_h = 1000, 1400
    # わずかな X ゆらぎを含む正常単調 ORDER の縦書き単段
    lines = [
        _vline(1, "第1行目の文章が右端から始まる。", x=860, y=100, width=26, height=900),
        _vline(2, "第2行目の文章がその左に続く。", x=800, y=100, width=26, height=900),
        _vline(3, "注記キャプション", x=804, y=1040, width=20, height=180),
        _vline(4, "第3行目の文章がさらに左へ並ぶ。", x=740, y=100, width=26, height=900),
        _vline(5, "第4行目の文章で段落が終わる。", x=680, y=100, width=26, height=620),
    ]
    expected = [l.text for l in lines]

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=True)
    assert [l.text for l in reordered] == expected
    assert all(l.column_id == 0 for l in reordered)


def test_vertical_two_tier_with_spanning_title_and_horizontal_footer():
    """
    右端の縦貫大見出しが段間水平ガターを塞いでいる縦書き上下2段組＋最下部横書きフッターで、
    「タイトル → 上段（右→左）→ 下段（右→左）→ 横書きフッター（上→下）」の順へ復元されること。
    """
    page_w, page_h = 569, 807
    lines = [
        _vline(1, "大見出しタイトル", x=502, y=338, width=17, height=272),
        # 上段（y=337..557）と下段（y=576..698）が壊れた順に混在（ガター19px）
        _vline(2, "上段右1", x=482, y=346, width=8, height=211),
        _vline(3, "下段右1", x=482, y=577, width=8, height=119),
        _vline(4, "上段左2", x=440, y=337, width=8, height=220),
        _vline(5, "下段左2", x=442, y=576, width=8, height=120),
        _vline(6, "上段左3", x=397, y=338, width=8, height=213),
        _vline(7, "下段左3", x=399, y=576, width=8, height=121),
        # 最下部の横書きフッター
        _hline(8, "お問合せ先 電話:026-000-0000", x=147, y=710, width=277, height=11),
        _hline(9, "メール test@example.jp", x=213, y=722, width=147, height=11),
    ]

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=True)
    assert [l.text for l in reordered] == [
        "大見出しタイトル",
        "上段右1",
        "上段左2",
        "上段左3",
        "下段右1",
        "下段左2",
        "下段左3",
        "お問合せ先 電話:026-000-0000",
        "メール test@example.jp",
    ]
    assert len({l.column_id for l in reordered[1:4]}) == 1
    assert len({l.column_id for l in reordered[4:7]}) == 1
    assert len({l.column_id for l in reordered[7:9]}) == 1
    assert len({reordered[0].column_id, reordered[1].column_id, reordered[4].column_id, reordered[7].column_id}) == 4


def test_horizontal_centered_section_heading_not_absorbed_into_middle_column():
    """
    3カラムの上または下に配置された単一行の中央見出しが、
    中央カラムの先頭・末尾に吸い込まれず Y カットで独立分離されること。
    """
    page_w, page_h = 728, 900
    lines = [
        _hline(1, "問題の核となる3つのポイント", x=253, y=647, width=200, height=17),
        _hline(2, "人口減少", x=79, y=684, width=80, height=14),
        _hline(3, "出生数の減少が続き", x=79, y=710, width=150, height=11),
        _hline(4, "今後の課題です。", x=79, y=728, width=140, height=11),
        _hline(5, "高齢化の進行", x=284, y=684, width=100, height=14),
        _hline(6, "高齢者人口が大きく増え", x=284, y=710, width=155, height=11),
        _hline(7, "医療費も増加します。", x=284, y=728, width=150, height=11),
        _hline(8, "社会の担い手不足", x=489, y=684, width=120, height=14),
        _hline(9, "働く世代の人口減少で", x=489, y=710, width=155, height=11),
        _hline(10, "人手不足が深刻化。", x=489, y=728, width=140, height=11),
    ]

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=False)
    assert reordered[0].text == "問題の核となる3つのポイント"
    assert [l.text for l in reordered[1:4]] == ["人口減少", "出生数の減少が続き", "今後の課題です。"]
    assert [l.text for l in reordered[4:7]] == ["高齢化の進行", "高齢者人口が大きく増え", "医療費も増加します。"]
    assert [l.text for l in reordered[7:10]] == ["社会の担い手不足", "働く世代の人口減少で", "人手不足が深刻化。"]


def test_mid_page_centered_heading_partitions_above_and_below_cards():
    """
    幅がページ幅の半分未満（約39%）の中段中央見出しでも、上下両方に本文がある場合は
    Pre-Mask 退避後に中央へ誤挿入されず、Y パーティションで「上セクション → 見出し → 下3カラム」に並ぶこと。
    """
    page_w, page_h = 728, 900
    lines = [
        _hline(1, "個人の負担が増える", x=487, y=360, width=157, height=18),
        _hline(2, "2040年の年齢別人口分布では", x=488, y=389, width=164, height=12),
        _hline(3, "(出典:総務省国勢調査)", x=383, y=547, width=257, height=8),
        _hline(4, "人口分布でわかる国の特徴", x=211, y=588, width=286, height=26),
        _hline(5, "富士山型", x=78, y=658, width=96, height=18),
        _hline(6, "特徴:若年層が多い。", x=77, y=692, width=153, height=11),
        _hline(7, "つりがね型", x=277, y=662, width=70, height=13),
        _hline(8, "特徴:出生率が低い。", x=276, y=693, width=152, height=11),
        _hline(9, "つぼ型", x=476, y=661, width=70, height=16),
        _hline(10, "特徴:高齢者の割合が高い。", x=475, y=692, width=152, height=11),
    ]

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=False)
    texts = [l.text for l in reordered]
    assert texts == [
        "個人の負担が増える",
        "2040年の年齢別人口分布では",
        "(出典:総務省国勢調査)",
        "人口分布でわかる国の特徴",
        "富士山型",
        "特徴:若年層が多い。",
        "つりがね型",
        "特徴:出生率が低い。",
        "つぼ型",
        "特徴:高齢者の割合が高い。",
    ]


def test_parallel_card_pair_with_sentence_end_and_spanning_footer_splits_cleanly():
    """
    左右並列の短いカード（句点「。」あり・広いガター）の下に2カラム跨ぎの補足行があっても、
    表内部と誤判定せず「左カード → 右カード → 下部補足」の順に分離されること。
    """
    page_w, page_h = 728, 900
    lines = [
        _hline(1, "指定介護施設", x=100, y=572, width=99, height=16),
        _hline(2, "訪問介護", x=319, y=571, width=66, height=17),
        _hline(3, "現在は利用者3人に対して1人の", x=70, y=738, width=160, height=11),
        _hline(4, "現在は1施設に対して2.5人の職", x=272, y=738, width=160, height=11),
        _hline(5, "職員が必要。", x=70, y=756, width=61, height=11),
        _hline(6, "員が必要。", x=272, y=756, width=49, height=11),
        _hline(7, "介護職員の数が今以上に足りなくなった場合、", x=96, y=792, width=339, height=11),
        _hline(8, "1人にかかる負担がさらに増える可能性も。", x=96, y=808, width=286, height=10),
        _hline(9, "介護施設では安全な介護や生活支援", x=466, y=592, width=185, height=12),
        _hline(10, "人員配置基準が定められています。", x=466, y=632, width=185, height=12),
        _hline(11, "負担人数が増える可能性もあります。", x=466, y=789, width=185, height=12),
    ]

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=False)
    assert [l.text for l in reordered[:8]] == [
        "指定介護施設",
        "現在は利用者3人に対して1人の",
        "職員が必要。",
        "訪問介護",
        "現在は1施設に対して2.5人の職",
        "員が必要。",
        "介護職員の数が今以上に足りなくなった場合、",
        "1人にかかる負担がさらに増える可能性も。",
    ]


def test_xycut_plus_plus_cross_modal_reinsertion_separates_footnote_and_heading():
    """
    XY-Cut++ の Cross-Modal Matching により、上段2カラムと下段2カラムの間に
    「※注釈（出典）」と「次セクション見出し」が連続して存在しても、
    注釈は上段2カラムの直後、見出しは下段2カラムの直前へ正確に再挿入されること。
    """
    from kkocr.md_reading_order import _node_from_line, _reinsert_pre_mask_nodes

    u_left = _hline(1, "上段左カラム", x=60, y=100, width=260, height=16)
    u_right = _hline(2, "上段右カラム", x=380, y=100, width=260, height=16)
    d_left = _hline(3, "下段左カラム", x=60, y=320, width=260, height=16)
    d_right = _hline(4, "下段右カラム", x=380, y=320, width=260, height=16)

    sub_groups = [
        ((60.0, 100.0, 320.0, 200.0), [u_left]),
        ((380.0, 100.0, 640.0, 200.0), [u_right]),
        ((60.0, 320.0, 320.0, 420.0), [d_left]),
        ((380.0, 320.0, 640.0, 420.0), [d_right]),
    ]

    footnote = _hline(5, "※出典: 総務省統計局", x=100, y=220, width=420, height=14)
    heading = _hline(6, "次のテーマの見出し", x=180, y=265, width=320, height=20)
    heading.heading_level = 2

    merged = _reinsert_pre_mask_nodes(
        sub_groups, [_node_from_line(footnote), _node_from_line(heading)], med_h=16.0
    )
    texts = [l.text for _, grp in merged for l in grp]
    assert texts == [
        "上段左カラム",
        "上段右カラム",
        "※出典: 総務省統計局",
        "次のテーマの見出し",
        "下段左カラム",
        "下段右カラム",
    ]


def test_vertical_three_tier_with_three_line_right_spanning_title():
    """
    右端に3行の太い縦貫大見出し（幅37〜38px）があり、その左側に縦書き上下3段組（幅12px）がある
    雑誌・扉レイアウトで、「大見出し3行 → 上段 → 中段 → 下段」の順に復元されること。
    """
    page_w, page_h = 728, 900
    lines = [
        _vline(1, "日本の発展を見続けてきた", x=638, y=176, width=37, height=452),
        _vline(2, "団塊ジュニア世代が", x=583, y=176, width=38, height=332),
        _vline(3, "一斉に高齢期を迎える", x=528, y=186, width=38, height=370),
        # 上段・中段・下段が壊れた ORDER で混在
        _vline(4, "中段右1", x=479, y=337, width=12, height=220),
        _vline(5, "上段右1", x=467, y=90, width=14, height=215),
        _vline(6, "下段右1", x=467, y=609, width=14, height=210),
        _vline(7, "上段左2", x=391, y=77, width=13, height=229),
        _vline(8, "中段左2", x=392, y=336, width=12, height=230),
        _vline(9, "下段左2", x=392, y=595, width=12, height=229),
        _vline(10, "上段左3", x=305, y=77, width=12, height=229),
        _vline(11, "中段左3", x=305, y=349, width=12, height=216),
        _vline(12, "下段左3", x=305, y=595, width=12, height=229),
    ]

    reordered = reorder_page_lines(lines, page_w=page_w, page_h=page_h, is_vertical=True)
    assert [l.text for l in reordered] == [
        "日本の発展を見続けてきた",
        "団塊ジュニア世代が",
        "一斉に高齢期を迎える",
        "上段右1",
        "上段左2",
        "上段左3",
        "中段右1",
        "中段左2",
        "中段左3",
        "下段右1",
        "下段左2",
        "下段左3",
    ]


def test_atomic_table_block_shielding_and_micro_overlap():
    """
    1. XML 明示 <BLOCK TYPE="表組"> で囲まれた広い列間 (60px) の表が XY-Cut で分断されないこと。
    2. -4px の微小重複がある2段組でも Soft Margin Shrink により左右カラムへ分離されること。
    """
    # 1. XML 明示 table_blocks による原子化保護
    table_lines = [
        _hline(1, "項目A", x=80, y=200, width=100),
        _hline(2, "説明テキストがここに入る文章です。", x=240, y=200, width=420),
        _hline(3, "項目B", x=80, y=240, width=100),
        _hline(4, "二つ目の項目に対する詳細な説明文です。", x=240, y=240, width=420),
        _hline(5, "項目C", x=80, y=280, width=100),
        _hline(6, "三つ目の項目に対する補足の説明文です。", x=240, y=280, width=420),
    ]
    tb_block = XmlLayoutBlock(
        block_type="表組", kind="table", x=70, y=190, width=600, height=120, conf=0.90
    )
    reordered_tbl = reorder_page_lines(
        table_lines, page_w=1000, page_h=1200, is_vertical=False, table_blocks=[tb_block]
    )
    # 表が左右に引き裂かれず、行順 (項目A -> 説明 -> 項目B -> ...) のまま維持されること
    assert [l.text for l in reordered_tbl] == [l.text for l in table_lines]

    # 2. -4px 微小重複のある2段組
    left_texts = [
        "左カラムの1行目であり右端が少しはみ出している。",
        "左カラムの2行目であり通常の長さで収まっている。",
        "左カラムの3行目であり通常の長さで収まっている。",
        "左カラムの4行目であり通常の長さで収まっている。",
    ]
    right_texts = [
        "右カラムの1行目は左端480から開始している。",
        "右カラムの2行目も同様に左端480から開始する。",
        "右カラムの3行目も同様に左端480から開始する。",
        "右カラムの4行目で右カラムの内容を終了する。",
    ]
    overlap_lines: List[StructuredLine] = []
    for i in range(4):
        y = 120 + i * 34
        # i==0 のみ x=60, width=424 -> x2=484（右カラム x=480 と -4px 重複）
        w_left = 424 if i == 0 else 400
        overlap_lines.append(_hline(i * 2 + 1, left_texts[i], x=60, y=y, width=w_left))
        overlap_lines.append(_hline(i * 2 + 2, right_texts[i], x=480, y=y, width=400))

    reordered_ov = reorder_page_lines(overlap_lines, page_w=1000, page_h=1200, is_vertical=False)
    assert [l.text for l in reordered_ov] == left_texts + right_texts


def test_multicolumn_figure_equation_column_flush_and_paragraph_metrics(tmp_path: Path):
    """
    多段組ページ内の図版・数式が「ページ全体 Y」ではなく「所属カラム内の Y」で
    正しい位置にフラッシュされ、さらにカラム単位の段落境界計算により右カラムの各行が
    不自然に1行ごとに分断されないことを検証する。
    """
    # 1. Assembler + assign_regions_to_columns 単体検証:
    #    左カラム (x=60..440) の途中に図版 (y=220..300)、
    #    右カラム (x=540..920) の上部 (y=190..250) に数式がある場合、
    #    右カラムの数式が左カラム処理中に誤フラッシュされないこと。
    col0_l1 = _hline(1, "左カラム前半の段落です。", x=60, y=100, width=380)
    col0_l1.ends_para = True
    col0_l2 = _hline(2, "左カラム後半の段落です。", x=60, y=340, width=380)
    col0_l2.starts_new_para = True
    col0_l2.ends_para = True

    col1_l1 = _hline(3, "右カラム前半の段落です。", x=540, y=100, width=380)
    col1_l1.ends_para = True
    col1_l2 = _hline(4, "右カラム後半の段落です。", x=540, y=290, width=380)
    col1_l2.starts_new_para = True
    col1_l2.ends_para = True

    ordered = reorder_page_lines(
        [col0_l1, col0_l2, col1_l1, col1_l2], page_w=1000, page_h=1200, is_vertical=False
    )
    fig_left = ExtractedVisualRegion(
        page_idx=1, x=80, y=220, width=320, height=80, kind="figure", image_path="assets/fig_left.png"
    )
    eq_right = ExtractedVisualRegion(
        page_idx=1,
        x=560,
        y=190,
        width=320,
        height=60,
        kind="equation",
        image_path="assets/eq_right.png",
        caption_hint="(1.1)",
    )
    regions = [fig_left, eq_right]
    assign_regions_to_columns(regions, ordered, is_vertical=False)
    assert fig_left.column_id == col0_l1.column_id
    assert eq_right.column_id == col1_l1.column_id
    assert fig_left.column_id != eq_right.column_id

    assembler = MarkdownDocumentAssembler(merge_paragraphs=True)
    assembler.append_page(1, ordered, pending_regions=regions)
    md_asm = assembler.build()

    pos_c0_1 = md_asm.index("左カラム前半の段落です。")
    pos_fig = md_asm.index("![図解](assets/fig_left.png)")
    pos_c0_2 = md_asm.index("左カラム後半の段落です。")
    pos_c1_1 = md_asm.index("右カラム前半の段落です。")
    pos_eq = md_asm.index("![数式 (1.1)](assets/eq_right.png)")
    pos_c1_2 = md_asm.index("右カラム後半の段落です。")
    assert pos_c0_1 < pos_fig < pos_c0_2 < pos_c1_1 < pos_eq < pos_c1_2

    # 2. build_structured_markdown 統合検証:
    #    2段組ページ（TEXTBLOCK なし独立行）で右カラムの連続文が1段落へ結合され、
    #    右カラムの数式ブロックが左カラムへ混入しないこと。
    img_dir = tmp_path / "captures"
    ocr_dir = tmp_path / "ocr"
    assets_dir = tmp_path / "assets"
    img_dir.mkdir()
    ocr_dir.mkdir()

    img = Image.new("RGB", (1000, 900), color=(255, 255, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([560, 210, 880, 260], fill=(20, 20, 20))
    img.save(str(img_dir / "page_0001.png"))

    xml_content = """<?xml version="1.0" encoding="utf-8"?>
<OCRDATASET>
  <PAGE IMAGENAME="page_0001.png" WIDTH="1000" HEIGHT="900">
    <LINE TYPE="本文" X="60" Y="100" WIDTH="380" HEIGHT="20" CONF="0.95" ORDER="1" STRING="左カラムの第1行はここで途切れずに"/>
    <LINE TYPE="本文" X="60" Y="132" WIDTH="380" HEIGHT="20" CONF="0.95" ORDER="2" STRING="次の行へと滑らかにつながっている。"/>
    <LINE TYPE="本文" X="60" Y="340" WIDTH="380" HEIGHT="20" CONF="0.95" ORDER="3" STRING="左カラム下段の独立した段落である。"/>
    <LINE TYPE="本文" X="540" Y="100" WIDTH="380" HEIGHT="20" CONF="0.95" ORDER="4" STRING="右カラムの第1行も同様に文の途中で"/>
    <LINE TYPE="本文" X="540" Y="132" WIDTH="380" HEIGHT="20" CONF="0.95" ORDER="5" STRING="次の行へ接続して1段落を構成する。"/>
    <LINE TYPE="本文" X="540" Y="320" WIDTH="380" HEIGHT="20" CONF="0.95" ORDER="6" STRING="右カラムの数式直後の解説段落である。"/>
    <BLOCK TYPE="数式" X="560" Y="205" WIDTH="320" HEIGHT="60" CONF="0.88"/>
  </PAGE>
</OCRDATASET>"""
    (ocr_dir / "page_0001.xml").write_text(xml_content, encoding="utf-8")

    md = build_structured_markdown(
        output_dir=str(ocr_dir),
        image_dir=str(img_dir),
        extract_figures=True,
        assets_dir=str(assets_dir),
    )

    # カラム単位の段落境界判定により左右それぞれの2行が正しく1段落へ結合されていること
    assert "左カラムの第1行はここで途切れずに次の行へと滑らかにつながっている。" in md
    assert "右カラムの第1行も同様に文の途中で次の行へ接続して1段落を構成する。" in md
    assert "![数式](" in md
    # 右カラムの数式が左カラム下段より後、右カラム解説段落より前に出力されること
    assert (
        md.index("左カラム下段の独立した段落である。")
        < md.index("右カラムの第1行も同様に文の途中で次の行へ接続して1段落を構成する。")
        < md.index("![数式](")
        < md.index("右カラムの数式直後の解説段落である。")
    )
