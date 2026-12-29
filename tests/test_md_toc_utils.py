"""
目次（TOC）解析・目次ページ構造化・見出し相互補正モジュール (md_toc_utils) の単体テスト
"""
from kkocr.md_layout_utils import DocumentContext, StructuredLine, TocEntry
from kkocr.md_toc_utils import (
    clean_single_toc_item,
    is_toc_page_by_features,
    match_and_repair_with_toc,
    repair_and_merge_textblock_headings_with_toc,
    split_and_clean_toc_line,
    structure_toc_page_lines,
)


def _make_line(
    text: str,
    *,
    page_idx: int = 0,
    order: int = 0,
    line_type: str = "本文",
    width: int = 18,
    height: int = 18,
    textblock_id: int = -1,
    is_caption_or_note: bool = False,
) -> StructuredLine:
    """テスト用の StructuredLine を簡易生成する。"""
    return StructuredLine(
        page_idx=page_idx,
        order=order,
        text=text,
        line_type=line_type,
        x=100,
        y=100 + order * 30,
        width=width,
        height=height,
        textblock_id=textblock_id,
        is_caption_or_note=is_caption_or_note,
    )


# ---------------------------------------------------------------------------
# clean_single_toc_item / split_and_clean_toc_line
# ---------------------------------------------------------------------------


def test_clean_single_toc_item_variants():
    assert clean_single_toc_item("") == ""
    assert clean_single_toc_item("   　 ") == ""

    # 点線リーダー＋ページ番号の除去
    assert clean_single_toc_item("第1章 はじめに……12") == "第1章 はじめに"
    assert clean_single_toc_item("序章・・・ 004") == "序章"

    # ハイフン/ダッシュ＋ページ番号、誘導矢印の除去
    assert clean_single_toc_item("コラム --16") == "コラム"
    assert clean_single_toc_item("コーヒーの淹れ方 ― 24") == "コーヒーの淹れ方"
    assert clean_single_toc_item("次のページへ →⇒") == "次のページへ"

    # 末尾単独ページ番号の除去と、文中数字（3選など）の保持
    assert clean_single_toc_item("はじめに 8") == "はじめに"
    assert clean_single_toc_item("おすすめ3選") == "おすすめ3選"

    # 不揃いな括弧の整形
    assert clean_single_toc_item("[フレンチプレス】") == "[フレンチプレス]"
    assert clean_single_toc_item("【エスプレッソ]") == "[エスプレッソ]"


def test_split_and_clean_toc_line_cases():
    assert split_and_clean_toc_line("") == []
    assert split_and_clean_toc_line("   ") == []

    # 「目次」単独と、書名＋目次＋最初の項目の分離
    assert split_and_clean_toc_line("目次") == ["目次"]
    assert split_and_clean_toc_line("珈琲の世界目次 まえがき") == ["目次", "まえがき"]

    # 最終項目＋別枠見出しの分離
    assert split_and_clean_toc_line("あとがき……120 この本の構成") == [
        "あとがき",
        "この本の構成",
    ]

    # 点線リーダー＋ページ番号で複数項目が1行に連結されたケース
    assert split_and_clean_toc_line("メリタ……28ハリオ……34") == [
        "メリタ",
        "ハリオ",
    ]

    # 「空白＋数字＋単位（歳）」は分割せず、後ろのリーダーのみ除去する
    assert split_and_clean_toc_line("理由 19歳を重ねてわかること……20") == [
        "理由 19歳を重ねてわかること",
    ]

    # 空白＋ページ番号＋次項目での分割
    assert split_and_clean_toc_line("第1節 導入 12 第2節 応用……24") == [
        "第1節 導入",
        "第2節 応用",
    ]


# ---------------------------------------------------------------------------
# is_toc_page_by_features
# ---------------------------------------------------------------------------


def test_is_toc_page_by_features_empty_and_explicit():
    # 空リスト・空行のみは False
    assert is_toc_page_by_features([]) is False
    assert is_toc_page_by_features([_make_line("   "), _make_line("")]) is False

    # 明示的「目次」＋点線リーダーは True
    toc_lines = [
        _make_line("目次"),
        _make_line("第1章 基礎……10"),
        _make_line("第2章 実践……40"),
    ]
    assert is_toc_page_by_features(toc_lines) is True

    # OCR誤認識「毛くじ」でも明示的目次として扱う
    assert is_toc_page_by_features([_make_line("毛くじ"), _make_line("はじめに……3")]) is True

    # 本文中に「目次」という語が1回出ただけの散文ページは False
    prose_with_toc_word = [_make_line("目次")] + [
        _make_line("これは長い本文の説明文であり、句点を含んでいます。") for _ in range(6)
    ]
    assert is_toc_page_by_features(prose_with_toc_word) is False


def test_is_toc_page_by_features_implicit_and_guards():
    # 明示的目次なしでも点線リーダー2行以上＋句点少なら True
    assert (
        is_toc_page_by_features(
            [_make_line("序章……4"), _make_line("第1章 概要……12")]
        )
        is True
    )

    # 明示的目次なしでも章見出し2行以上＋句点少なら True
    assert (
        is_toc_page_by_features(
            [_make_line("第1章 導入"), _make_line("第2章 展開")]
        )
        is True
    )

    # 明示的目次なしでも先頭2桁番号5行以上＋句点少なら True
    num_lines = [_make_line(f"0{i} 項目タイトル{i}") for i in range(1, 6)]
    assert is_toc_page_by_features(num_lines) is True

    # 本文除外ガード: 句点行3件以上は False
    prose_guard = [
        _make_line("序章……4"),
        _make_line("第1章……10"),
        _make_line("これは本文の最初の文です。"),
        _make_line("これは本文の二番目の文です。"),
        _make_line("これは本文の三番目の文です。"),
    ]
    assert is_toc_page_by_features(prose_guard) is False

    # 本文除外ガード: 60行以上は False
    many_lines = [_make_line(f"0{i % 9 + 1} 項目") for i in range(60)]
    assert is_toc_page_by_features(many_lines) is False


def test_is_toc_page_by_features_continuation():
    # 前ページが目次のとき、章見出し1件＋句点なしなら継続とみなす
    cont_lines = [_make_line("第3章 応用編"), _make_line("細かな手順")]
    assert is_toc_page_by_features(cont_lines, is_currently_in_toc=True) is True
    # 非目次状態からは章見出し1件だけでは False
    assert is_toc_page_by_features(cont_lines, is_currently_in_toc=False) is False

    # 継続中でも56行以上になると False
    too_many = [_make_line("第3章 応用編")] + [_make_line("項目") for _ in range(55)]
    assert is_toc_page_by_features(too_many, is_currently_in_toc=True) is False


# ---------------------------------------------------------------------------
# match_and_repair_with_toc
# ---------------------------------------------------------------------------


def test_match_and_repair_with_toc_guards_and_exact():
    entry = TocEntry(title="第1章 珈琲の淹れ方", norm_title="第1章珈琲の淹れ方", level=1)

    # 異常系・早期リターン条件
    assert match_and_repair_with_toc("", [entry]) is None
    assert match_and_repair_with_toc("第1章 珈琲の淹れ方", []) is None
    assert match_and_repair_with_toc("あ" * 56, [entry]) is None
    assert match_and_repair_with_toc("第1章 珈琲の淹れ方。", [entry]) is None
    assert match_and_repair_with_toc("あ", [entry]) is None

    # 同義語（珈琲 ⇔ コーヒー）正規化での一致
    matched = match_and_repair_with_toc("第1章 コーヒーの淹れ方", [entry])
    assert matched is entry


def test_match_and_repair_with_toc_chapter_and_slash_guards():
    entries = [
        TocEntry(title="第1章 はじめに", norm_title="第1章はじめに", level=1),
        TocEntry(title="メリタ / ハリオの比較", norm_title="メリタハリオの比較", level=2),
    ]

    # 章番号が異なる場合はファジー一致でも誤マッチさせない
    assert match_and_repair_with_toc("第2章 はじめに", entries) is None
    assert match_and_repair_with_toc("はじめに", entries) is None

    # スラッシュ区切りの複合見出しに対し、スラッシュなしの短い一般語は誤マッチしない
    assert match_and_repair_with_toc("メリタの比較", entries) is None


def test_match_and_repair_with_toc_mutual_repair():
    # ケース1: 目次側の括弧が正しく閉じており、本文側が欠落している -> 目次側を採用し line_ref も同期
    toc_line_1 = _make_line("「正しい知識」を学ぶ")
    entry1 = TocEntry(
        title="[COLUMN] 「正しい知識」を学ぶ",
        norm_title="column正しい知識を学ぶ",
        level=2,
        line_ref=toc_line_1,
    )
    res1 = match_and_repair_with_toc("「正しい知識を学ぶ", [entry1])
    assert res1 is entry1
    assert entry1.title == "「正しい知識」を学ぶ"
    assert toc_line_1.text == "「正しい知識」を学ぶ"

    # ケース2: 本文側の括弧が閉じており、目次側が未閉じ -> 本文側で目次と line_ref を修復
    toc_line_2 = _make_line("「美味しい珈琲の秘密")
    entry2 = TocEntry(
        title="「美味しい珈琲の秘密",
        norm_title="美味しい珈琲の秘密",
        level=2,
        line_ref=toc_line_2,
    )
    res2 = match_and_repair_with_toc("「美味しい珈琲の秘密」", [entry2])
    assert res2 is entry2
    assert entry2.title == "「美味しい珈琲の秘密」"
    assert toc_line_2.text == "「美味しい珈琲の秘密」"

    # ケース3: 短い見出しの閾値（norm長 < 5 は 0.88 以上が必要）
    short_entry = TocEntry(title="終章", norm_title="終章", level=1)
    assert match_and_repair_with_toc("序章", [short_entry]) is None


# ---------------------------------------------------------------------------
# repair_and_merge_textblock_headings_with_toc
# ---------------------------------------------------------------------------


def test_repair_and_merge_textblock_headings_guards():
    lines = [_make_line("第1章", textblock_id=1), _make_line("概要", textblock_id=1)]

    # has_toc=False や toc_entries 空なら無変更
    ctx_empty = DocumentContext(has_toc=False, toc_entries=[])
    assert repair_and_merge_textblock_headings_with_toc(lines, ctx_empty) == lines
    assert repair_and_merge_textblock_headings_with_toc([], ctx_empty) == []

    # 18文字以上かつ句点を含む長文段落を含むブロックは対象外
    ctx = DocumentContext(
        has_toc=True,
        toc_entries=[TocEntry(title="これはとても長い段落のテストです", norm_title="これはとても長い段落のテストです", level=2)],
    )
    prose_tb = [
        _make_line("これはとても長い段落のテストです。", textblock_id=2),
        _make_line("続きの文章。", textblock_id=2),
    ]
    res = repair_and_merge_textblock_headings_with_toc(prose_tb, ctx)
    assert len(res) == 2


def test_repair_and_merge_textblock_headings_step_a_and_b():
    # Step A: 2行に分割されたタイトルを結合して目次照合・統合する
    ctx = DocumentContext(
        has_toc=True,
        toc_entries=[
            TocEntry(title="第1章 美味しい珈琲の淹れ方", norm_title="第1章美味しい珈琲の淹れ方", level=1),
            TocEntry(title="縦書き見出しの復元テスト", norm_title="縦書き見出しの復元テスト", level=2),
        ],
    )
    step_a_lines = [
        _make_line("第1章", line_type="タイトル本文", width=22, height=22, textblock_id=10, order=0),
        _make_line("美味しい珈琲の淹れ方", line_type="タイトル本文", width=26, height=24, textblock_id=10, order=1),
        _make_line("本文の開始行です。", line_type="本文", textblock_id=-1, order=2),
    ]
    merged_a = repair_and_merge_textblock_headings_with_toc(step_a_lines, ctx)
    assert len(merged_a) == 2
    assert merged_a[0].text == "第1章 美味しい珈琲の淹れ方"
    assert merged_a[0].heading_level == 1
    assert merged_a[0].width == 26
    assert merged_a[0].height == 24
    assert merged_a[0].starts_new_para is True
    assert merged_a[0].ends_para is True

    # Step B: 縦書き横スライス等で文字順が崩れたブロックを和文文字集合（Bag-of-CJK-Chars）で復元
    step_b_lines = [
        _make_line("縦書き見出", line_type="本文", width=20, height=20, textblock_id=20, order=0),
        _make_line("しの復元テス", line_type="本文", width=20, height=20, textblock_id=20, order=1),
        _make_line("トト", line_type="本文", width=20, height=20, textblock_id=20, order=2),
    ]
    merged_b = repair_and_merge_textblock_headings_with_toc(step_b_lines, ctx)
    assert len(merged_b) == 1
    assert merged_b[0].text == "縦書き見出しの復元テスト"
    assert merged_b[0].heading_level == 2
    assert merged_b[0].line_type == "タイトル本文"


# ---------------------------------------------------------------------------
# structure_toc_page_lines
# ---------------------------------------------------------------------------


def test_structure_toc_page_lines_full_flow():
    assert structure_toc_page_lines([], DocumentContext()) == []

    ctx = DocumentContext(toc_pages={0})
    raw_lines = [
        # 特大扉キャッチコピー（char_sz >= 34, len <= 12）
        _make_line("珈琲入門", order=0, width=40, height=40),
        # 書名＋目次＋まえがきの混在行
        _make_line("珈琲の本目次 まえがき……3", order=1, width=16, height=16),
        # 章見出し（サイズ大きめ）
        _make_line("第1章 豆の選び方……10", order=2, width=22, height=22),
        # 節項目と同一ページ内重複
        _make_line("焙煎度合いの違い……14", order=3, width=16, height=16),
        _make_line("焙煎度合いの違い……14", order=4, width=16, height=16),
        # 最終目次項目 -> ここで toc_closed=True
        _make_line("おわりに……120", order=5, width=16, height=16),
        # 目次終了後のクレジット行と別枠コラム
        _make_line("装丁：山田太郎", order=6, width=14, height=14),
        _make_line("編集協力：鈴木花子", order=7, width=14, height=14),
    ]

    structured = structure_toc_page_lines(raw_lines, ctx)

    # 先頭は H1 バナー、続いて H2 目次見出し
    assert structured[0].text == "珈琲入門"
    assert structured[0].heading_level == 1
    assert structured[1].text == "目次"
    assert structured[1].heading_level == 2

    # 目次項目（まえがき・第1章・焙煎度合いの違い・おわりに）が重複なく抽出される
    toc_items = [l for l in structured if l.line_type == "目次項目"]
    assert [l.text for l in toc_items] == [
        "まえがき",
        "第1章 豆の選び方",
        "焙煎度合いの違い",
        "おわりに",
    ]
    assert toc_items[1].is_toc_chapter is True
    assert toc_items[2].is_toc_item is True

    # DocumentContext.toc_entries に4件登録されている
    assert len(ctx.toc_entries) == 4
    assert ctx.toc_entries[1].level == 1
    assert ctx.toc_entries[2].level == 2

    # おわりに以降のクレジット行は注記（is_caption_or_note=True）として扱われる
    credits = [l for l in structured if l.line_type == "注記"]
    assert [l.text for l in credits] == ["装丁：山田太郎", "編集協力：鈴木花子"]
    assert all(l.is_caption_or_note for l in credits)


def test_structure_toc_page_lines_continuation_page_no_duplicate_header():
    # 0ページ目がすでに toc_pages にある場合、1ページ目では「## 目次」ヘッダを再出力しない
    existing_entry = TocEntry(title="第1章 基礎", norm_title="第1章基礎", level=1, page_idx=0)
    ctx = DocumentContext(toc_pages={0, 1}, toc_entries=[existing_entry])

    page1_lines = [
        _make_line("第1章 基礎……10", page_idx=1, order=0, width=20, height=20),
        _make_line("第2章 応用……50", page_idx=1, order=1, width=20, height=20),
    ]
    structured = structure_toc_page_lines(page1_lines, ctx)

    assert all(not (l.text == "目次" and l.heading_level == 2) for l in structured)
    assert len(structured) == 2
    # 既存エントリの line_ref が新しい行に同期される
    assert existing_entry.line_ref is structured[0]
    assert len(ctx.toc_entries) == 2
