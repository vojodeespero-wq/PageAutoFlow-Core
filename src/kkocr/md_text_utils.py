"""
PageAutoFlow Markdown テキスト整形・ノイズ除去ユーティリティ
"""
import re
from typing import Optional

# 「一」で始まる正当な日本語語彙パターン（上端枠線ノイズ「一」との区別用）
VALID_ICHI_SECOND_CHARS = set(
    "人一二三四五六七八九十百千万億兆個つ目番度回月年週日時間分秒"
    "般気斉変環端翼線角因石掃蹴新転途様括任存瞥考読見聴味流級等員家族門派団帯面辺隅箇所点滴粒片抹縷握悶騒苦労"
    "方部定種様致連貫徹挙動歩生懸命瞬見識見解戦"
)

# 文末とみなす記号集合（ハイブリッド段落結合用）
SENTENCE_END_CHARS = set("。！？!?…‥）」』】〕〉》”’\"')")

# 助詞・接続助詞・読点など「文が確実に継続している」末尾文字
STRONG_CONTINUATION_END_CHARS = set("、，・―─ー「『（([｛〈《【てにをはがのとでへやもか")

# 話者名候補から除外する一般的な接続詞・副詞・指示語・記号
NON_SPEAKER_WORDS = {
    "しかし", "そして", "ただ", "ただし", "また", "でも", "つまり", "なぜなら",
    "たとえば", "例えば", "もちろん", "じつは", "実は", "ちなみに", "さらに",
    "あるいは", "または", "そこで", "すると", "ところが", "したがって", "ゆえに",
    "なお", "もっとも", "いわゆる", "いわば", "かりに", "仮に", "もし",
    "目次", "まえがき", "はじめに", "おわりに", "あとがき", "序章", "終章",
    "プロローグ", "エピローグ", "解説", "注記", "出典", "著者", "訳者", "編者",
}

# 標準的な章・節見出しの正規表現パターン
RE_CHAPTER_HEADING = re.compile(
    r"^(第\s*[0-9０-９一二三四五六七八九十百千]+\s*[章部編節講話回]|Chapter\s*\d+|CHAPTER\s*\d+|PART\s*\d+|Part\s*\d+)"
)
RE_SECTION_HEADING = re.compile(
    r"^(まえがき|あとがき|プロローグ|エピローグ|序章|終章|おわりに|はじめに|この本の構成|解説|謝辞|参考文献|索引)$"
)
RE_TOC_EXPLICIT = re.compile(r"^(目次|もくじ|INDEX|CONTENTS|Contents)$")
RE_TOC_CLOSING_ITEM = re.compile(r"^(あとがき|おわりに|終章|エピローグ|索引|参考文献|解説)")
RE_DOT_LEADER = re.compile(r"[…‥・\.．]{2,}")
RE_CREDIT_KEYWORD = re.compile(
    r"^(カバーデザイン|カバーイラスト|カバー写真|装丁|装幀|ブックデザイン|デザイン|編集協力|編集|撮影|イラスト|協力|発行所|発行者|印刷)"
)


def is_cjk_char(ch: str) -> bool:
    """文字が日本語/CJK文字かどうかを判定"""
    if not ch:
        return False
    cp = ord(ch)
    return (
        0x3040 <= cp <= 0x30FF
        or 0x3400 <= cp <= 0x4DBF
        or 0x4E00 <= cp <= 0x9FFF
        or 0xF900 <= cp <= 0xFAFF
        or 0xFF00 <= cp <= 0xFFEF
    )


def _is_ascii_digit(ch: str) -> bool:
    """文字が数字（半角・全角）かどうかを判定"""
    return ch.isdigit()


def _has_unclosed_brackets(text: str) -> bool:
    """テキスト内に閉じられていない括弧・カギ括弧があるかを判定"""
    pairs = [("「", "」"), ("『", "』"), ("（", "）"), ("(", ")"), ("【", "】"), ("〈", "〉"), ("《", "》")]
    for op, cl in pairs:
        if text.count(op) > text.count(cl):
            return True
    return False


def _clean_unpaired_closing_brackets_in_text(text: str) -> str:
    """
    段落内で対応する開き括弧「がないのに、文中の単語途中に誤挿入された孤立「」」を除去する。
    """
    if "」" not in text:
        return text
    open_cnt = text.count("「")
    close_cnt = text.count("」")
    if close_cnt <= open_cnt:
        return text

    result = []
    depth = 0
    for i, ch in enumerate(text):
        if ch == "「":
            depth += 1
            result.append(ch)
        elif ch == "」":
            if depth > 0:
                depth -= 1
                result.append(ch)
            else:
                prev_c = text[i - 1] if i > 0 else ""
                next_c = text[i + 1] if i + 1 < len(text) else ""
                if (is_cjk_char(prev_c) or prev_c.isalnum()) and (
                    is_cjk_char(next_c) or next_c in "。、，．！？!?"
                ):
                    continue
                result.append(ch)
        else:
            result.append(ch)
    return "".join(result)


def _normalize_cjk_spacing(text: str) -> str:
    """
    和文句読点直後の不要な半角スペースや、行跨ぎで分断された西暦・数値内のスペースを正規化する。
    """
    if not text:
        return text
    text = re.sub(r"([、。，．「『（【〈《])[ ]+", r"\1", text)
    text = re.sub(r"[ ]+([、。，．」』）】〉》])", r"\1", text)
    text = re.sub(
        r"(\d)[ ]+(\d+\s*(?:年|月|日|時|分|秒|%|％|人|回|度|章|部|編|節|条|歳|代|世紀|選|週|万|億|兆|円|ドル))",
        r"\1\2",
        text,
    )
    return text


def join_two_text_segments(first_seg: str, second_seg: str) -> str:
    """
    2つの行テキストを折り返し結合する。
    """
    if not first_seg:
        return second_seg
    if not second_seg:
        return first_seg

    if (
        first_seg.endswith("」")
        and first_seg.count("「") < first_seg.count("」")
        and len(first_seg) >= 2
        and is_cjk_char(first_seg[-2])
        and is_cjk_char(second_seg[0])
    ):
        first_seg = first_seg[:-1]
        if not first_seg:
            return second_seg

    prev_ch = first_seg[-1]
    next_ch = second_seg[0]
    opening_punct = set("([{（［｛〈《「『【")
    closing_punct = set(",.;:!?%)]}、。，．！？：；）］｝〉》」』】％")
    hyphens = set("-‐‑–—")

    if prev_ch in hyphens:
        return first_seg + second_seg
    if _is_ascii_digit(prev_ch) and _is_ascii_digit(next_ch):
        return first_seg + second_seg

    # URL が行跨ぎで分断された場合はスペースを入れずに結合する
    if re.search(r"https?://[^\s]+$", first_seg) and re.match(r"^[A-Za-z0-9\-._~:/?#\[\]@!$&'()*+,;=%]+", second_seg):
        return first_seg + second_seg

    need_space = (
        not prev_ch.isspace()
        and not next_ch.isspace()
        and not is_cjk_char(prev_ch)
        and not is_cjk_char(next_ch)
        and prev_ch not in opening_punct
        and next_ch not in closing_punct
        and (prev_ch.isalnum() or prev_ch in "'\"")
        and (next_ch.isalnum() or next_ch in "'\"")
    )
    joined = first_seg + (" " if need_space else "") + second_seg
    return _normalize_cjk_spacing(joined)


def _clean_border_artifact_text(
    text: str, y: int, first_ink_y: int, is_vertical: bool
) -> str:
    """キャプチャ領域の上端枠線が先頭文字として誤認識されたノイズを除去する。"""
    if not text or not is_vertical:
        return text

    first_ch = text[0]
    second_ch = text[1] if len(text) > 1 else ""

    if y <= 5 and first_ink_y >= 10 and first_ch in ("一", "「") and len(text) >= 2:
        return text[1:].lstrip()

    if y <= 4 and first_ch == "「":
        return text[1:].lstrip()

    if first_ch == "一" and len(text) >= 2:
        if y <= 5 or (first_ink_y - y >= 12):
            if second_ch not in VALID_ICHI_SECOND_CHARS:
                return text[1:].lstrip()

    return text


def is_non_heading_noise(text: str) -> bool:
    """見出し（H1〜H3）に昇格させてはならない非見出しテキストを判定する。"""
    s = text.strip()
    if not s:
        return True

    if re.match(
        r"^[0-9０-９一二三四五六七八九十]{1,4}\s*年?\s*[0-9０-９一二三四五六七八九十]{1,2}\s*月(\s*[0-9０-９一二三四五六七八九十]{1,2}\s*日)?$",
        s,
    ):
        return True

    if re.match(r"^[↓↑←→⇒⇐↘↙↗↖※＊\*・◎○]", s):
        return True
    if "実勢価格" in s or "税込" in s:
        return True

    if len(s) <= 3 and s[-1] in "」』）)。、，．!！?？":
        return True

    if re.match(
        r"^[\s　0-9０-９\.．,，/／\-―─—~～+＋*＊=＝:：;；!！?？()（）\[\]【】〔〕「」『』｛｝{}<>＜＞\"'”’`´●○◎★☆◆◇■□▲▼△▽※〒＄$％%＆&＠@#＃…‥・〃々〆〇]+$",
        s,
    ):
        return True
    if re.match(
        r"^[●○◎★☆◆◇■□]?[0-9０-９一二三四五六七八九十百千]+\s*(?:番|号|個|つ|人|杯|度|秒|分|時間|回|選|歳|代|年|月|日|%|％|g|ｇ|m|ｍ|c|ｃ|mL|ml|L|Ｌ|円|位|段|目|校|枚)$",
        s,
    ):
        return True

    has_jp = any(is_cjk_char(ch) for ch in s if ch not in "・…‥ー―─「」『』（）()【】〔〕")
    if not has_jp:
        alpha_only = re.sub(r"[^a-zA-Z]", "", s)
        if len(alpha_only) <= 3:
            return True

    if len(s) == 1 and not s.isdigit() and s not in "一二三四五六七八九十":
        return True

    if "」" in s and "「" not in s and len(s) <= 10:
        return True
    if ("「" in s and "」" not in s and len(s) <= 4) or ("【" in s and "】" not in s and len(s) <= 6):
        return True

    if re.search(r"(.)\1{4,}", s):
        return True

    # 小数点を含む単なる数値・記号列（例: "601.8", "1.0"）は見出しにしない
    if re.match(r"^[0-9０-９]+(?:\.[0-9０-９]+)+$", s):
        return True

    return False


_is_non_heading_noise = is_non_heading_noise


def _deduplicate_heading_text(text: str) -> str:
    """見出しテキスト内の重複プレフィックスを正規化する。"""
    s = text.strip()
    if not s:
        return s

    s = re.sub(
        r"^(第\s*[0-9０-９一二三四五六七八九十百]+\s*[章部編節])\s+\1\s*",
        r"\1 ",
        s,
    )
    s = re.sub(
        r"^(第\s*[0-9０-９一二三四五六七八九十百]+\s*[章部編節])\1\s*",
        r"\1 ",
        s,
    )

    tokens = s.split()
    if len(tokens) >= 2:
        deduped = [tokens[0]]
        for tk in tokens[1:]:
            if tk == deduped[-1]:
                continue
            if tk.startswith(deduped[-1]) and RE_CHAPTER_HEADING.match(deduped[-1]):
                deduped[-1] = tk
                continue
            deduped.append(tk)
        s = " ".join(deduped)

    s = re.sub(r"^(第[0-9０-９一二三四五六七八九十百]+[章部編節])([^\s　])", r"\1 \2", s)
    return s.strip()


# 丸数字 ①〜⑳ の数値マッピング
_CIRCLED_NUMBER_MAP = {chr(0x2460 + i): str(i + 1) for i in range(20)}

# 単独行に分断された部分番号・リストマーカーのパターン (markitdown の PARTIAL_NUMBERING_PATTERN 参考)
_RE_STANDALONE_LIST_MARKER = re.compile(
    r"^(?:\.\d+|[0-9０-９]{1,3}[\.．\)]|[（(][0-9０-９]{1,3}[）)]|[①-⑳]|[・•▪▫‣◦])$"
)

# 箇条書きリスト行頭パターン
_RE_BULLET_LIST = re.compile(r"^([・•▪▫‣◦]|[-*]\s+)\s*(.+)$")

# 番号付きリスト行頭パターン (例: "1. 項目", "１．項目", "1) 項目", "(1) 項目", "（１）項目", "① 項目")
_RE_ORDERED_LIST_DOT = re.compile(r"^([0-9０-９]{1,3})[\.．\)]\s*(.+)$")
_RE_ORDERED_LIST_PAREN = re.compile(r"^[（(]([0-9０-９]{1,3})[）)]\s*(.+)$")
_RE_ORDERED_LIST_CIRCLED = re.compile(r"^([①-⑳])\s*(.+)$")
_RE_PARTIAL_NUMBERING_ITEM = re.compile(r"^(\.\d+)\s+(.+)$")


def _to_ascii_digits(s: str) -> str:
    """全角数字を半角数字に変換する。"""
    return "".join(
        chr(ord(c) - 0xFEE0) if 0xFF10 <= ord(c) <= 0xFF19 else c
        for c in s
    )


def is_standalone_list_marker(text: str) -> Optional[str]:
    """
    OCR により本文から分離して単独行になったリストマーカー・部分番号（例: '1.', '.1', '(1)', '①', '・'）を
    検出し、正規化されたマーカー文字列を返す。該当しない場合は None。
    """
    s = text.strip()
    if not s or not _RE_STANDALONE_LIST_MARKER.match(s):
        return None
    if s[0] in _CIRCLED_NUMBER_MAP:
        return f"{_CIRCLED_NUMBER_MAP[s[0]]}."
    m_paren = re.match(r"^[（(]([0-9０-９]{1,3})[）)]$", s)
    if m_paren:
        return f"{_to_ascii_digits(m_paren.group(1))}."
    m_num = re.match(r"^([0-9０-９]{1,3})[\.．\)]$", s)
    if m_num:
        return f"{_to_ascii_digits(m_num.group(1))}."
    return s


def detect_list_item(text: str) -> Optional[tuple[str, str]]:
    """
    テキストが箇条書きまたは番号付きリスト項目であるかを判定し、
    (正規化マーカー, 本文テキスト) のタプルを返す。該当しない場合は None。
    例:
        '・豆の選び方' -> ('-', '豆の選び方')
        '1. お湯を沸かす' -> ('1.', 'お湯を沸かす')
        '(2) 蒸らす' -> ('2.', '蒸らす')
        '① 準備する' -> ('1.', '準備する')
    """
    s = text.strip()
    if not s:
        return None

    m_bullet = _RE_BULLET_LIST.match(s)
    if m_bullet:
        body = m_bullet.group(2).strip()
        if body and not is_non_heading_noise(body):
            return "-", body

    m_ord_dot = _RE_ORDERED_LIST_DOT.match(s)
    if m_ord_dot:
        num = _to_ascii_digits(m_ord_dot.group(1))
        body = m_ord_dot.group(2).strip()
        # 小数点 (例: 1.5, 3.14) や日付/西暦、単なる数値は除外
        if body and not body[0].isdigit() and not re.match(r"^(?:年|月|日|時|分|秒|%|％|円|万|億)", body):
            return f"{num}.", body

    m_ord_paren = _RE_ORDERED_LIST_PAREN.match(s)
    if m_ord_paren:
        num = _to_ascii_digits(m_ord_paren.group(1))
        body = m_ord_paren.group(2).strip()
        if body:
            return f"{num}.", body

    m_circ = _RE_ORDERED_LIST_CIRCLED.match(s)
    if m_circ:
        num = _CIRCLED_NUMBER_MAP[m_circ.group(1)]
        body = m_circ.group(2).strip()
        if body:
            return f"{num}.", body

    m_part = _RE_PARTIAL_NUMBERING_ITEM.match(s)
    if m_part:
        body = m_part.group(2).strip()
        if body:
            return "-", f"{m_part.group(1)} {body}"

    return None


def normalize_markdown_output(md: str) -> str:
    """
    生成された Markdown テキストを CommonMark / GFM 準拠のクリーンな形式へ後処理正規化する。
    (microsoft/markitdown の後処理思想を参考)
    - ゼロ幅文字・不可視制御文字の除去
    - 行末の不要な空白の除去
    - 見出し行前後の空行保証
    - 3つ以上の連続改行を2つに圧縮
    """
    if not md:
        return ""

    # ゼロ幅スペース・BOM・不可視制御文字を除去（\n, \t は保持）
    cleaned = re.sub(r"[\u200b\u200c\u200d\ufeff\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", "", md)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")

    lines = [line.rstrip() for line in cleaned.split("\n")]
    normalized_lines: list[str] = []
    for idx, line in enumerate(lines):
        is_heading = bool(re.match(r"^#{1,6}\s+\S", line))
        if is_heading and normalized_lines and normalized_lines[-1] != "":
            normalized_lines.append("")
        normalized_lines.append(line)
        if is_heading and idx + 1 < len(lines) and lines[idx + 1] != "":
            normalized_lines.append("")

    result = "\n".join(normalized_lines)
    result = re.sub(r"\n{3,}", "\n\n", result)
    return result.strip()


# 公開エイリアス（外部モジュールからのプライベート関数直接依存を解消）
deduplicate_heading_text = _deduplicate_heading_text
