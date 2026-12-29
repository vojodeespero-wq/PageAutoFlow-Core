"""
PageAutoFlow 目次（TOC）解析・目次ページ構造化・見出し相互補正モジュール

目次ページの判定、目次項目の分割・クレンジング、目次辞書 (TocEntry) とのファジー照合、
TEXTBLOCK 内の複数行見出し結合・崩れ修復、および目次ページ構造化を提供する。
"""
import difflib
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

from kkocr.md_layout_utils import (
    DocumentContext,
    StructuredLine,
    TocEntry,
    is_raw_page_likely_toc,
    is_valid_toc_leader_line,
    normalize_for_match,
    normalize_for_toc_compare,
)
from kkocr.md_text_utils import (
    RE_CHAPTER_HEADING,
    RE_CREDIT_KEYWORD,
    RE_SECTION_HEADING,
    RE_TOC_CLOSING_ITEM,
    RE_TOC_EXPLICIT,
    _clean_unpaired_closing_brackets_in_text,
    _deduplicate_heading_text,
    _has_unclosed_brackets,
    _is_non_heading_noise,
)


def split_and_clean_toc_line(raw_text: str) -> List[str]:
    """
    目次ページ内の1行テキストから:
    1. 「書名＋目次＋まえがき」の混入分離
    2. 「……2222専業主婦から...」や「理由 19歳を重ねて...」「メリタ……28ハリオ……34」のような連結項目の分割
    3. 末尾の点線リーダー・ハイフン番号・矢印・誤認識ページ番号（……2222、--16、→等）の除去
    を行い、クリーンな目次項目リストを返す。
    """
    s = raw_text.strip()
    if not s:
        return []

    # 1. 「常識なき世界を生き延びるために目次 まえがき」のような先頭目次行の分離
    m_toc_embed = re.match(r"^.*?目次[\s　]*(.*)$", s)
    if m_toc_embed and s != "目次":
        rest = m_toc_embed.group(1).strip()
        items = ["目次"]
        if rest:
            items.extend(split_and_clean_toc_line(rest))
        return items

    # 2. 「おわりに……55 この本の構成」のような最終目次項目＋別見出しの分離
    m_end_col = re.match(
        r"^((?:おわりに|あとがき|索引|参考文献)[…‥・\.．0-9０-９\s　]+)([^\s0-9０-９…‥・\.．].*)$",
        s,
    )
    if m_end_col:
        first_part = clean_single_toc_item(m_end_col.group(1))
        second_part = m_end_col.group(2).strip()
        res = []
        if first_part:
            res.append(first_part)
        if second_part:
            res.append(second_part)
        return res

    # 3. 点線リーダー＋数字（例: ……2222, …54, ………4）の直後に次の項目が繋がっている箇所で分割
    parts = re.split(r"(?:[…‥]+|[・\.．]{2,})\s*[0-9０-９]+\s*(?=[^\s0-9０-９…‥・\.．])", s)

    # さらに「空白＋数字＋空白（または和文/英字）」で複数項目が1行に入っているケースの分割
    expanded_parts: List[str] = []
    for p in parts:
        sub_parts = re.split(
            r"\s+[0-9]{1,3}\s+(?=[ぁ-んァ-ヶ一-龠a-zA-Z「『”\"\[【])",
            p,
        )
        for sp in sub_parts:
            m_mid_page = re.match(
                r"^(.{6,}?)\s+[0-9]{1,3}(?=[ぁ-んァ-ヶ一-龠「『”\"](?!(?:年|月|日|歳|代|選|週|回|章|部|人|つ|個|時間|分)))"
                r"(.+)$",
                sp,
            )
            if m_mid_page:
                expanded_parts.append(m_mid_page.group(1))
                expanded_parts.append(m_mid_page.group(2))
            else:
                expanded_parts.append(sp)

    cleaned_items: List[str] = []
    for item in expanded_parts:
        c = clean_single_toc_item(item)
        if c:
            cleaned_items.append(c)

    return cleaned_items


def clean_single_toc_item(text: str) -> str:
    """単一の目次項目から末尾の点線リーダー・ハイフンページ番号・誘導矢印を除去する"""
    s = text.strip()
    if not s:
        return ""
    # 末尾の点線リーダー＋数字・記号（……2222, ………00, …62 等）を除去
    s = re.sub(r"[\s　]*(?:[…‥]+|[・\.．]{2,})[0-9０-９…‥・\.．。、\s　]*$", "", s)
    # 末尾のハイフン/ダッシュ＋ページ番号（!-12, --16, -20 等）を除去
    s = re.sub(r"[\s　]*(?:\-\-|―|─|—|\-)\s*[0-9０-９]{1,4}$", "", s)
    # 末尾の誘導矢印（→, ⇒）を除去
    s = re.sub(r"[\s　]*[→⇒]+$", "", s)
    # 末尾に単独で付いたページ番号（空白＋数字のみ）を除去（ただし「第1章」や「3選」は保持）
    s = re.sub(r"[\s　]+[0-9０-９]{1,4}$", "", s)
    # 不揃いな括弧（[フレンチプレス】 → [フレンチプレス]）の整形
    s = re.sub(r"^\[([^\]]+)】$", r"[\1]", s)
    s = re.sub(r"^【([^】]+)\]$", r"[\1]", s)
    # 先頭や途中に残った不要な連続空白・重複章番号を正規化
    s = _deduplicate_heading_text(s)
    s = _clean_unpaired_closing_brackets_in_text(s)
    return s.strip()


def is_toc_page_by_features(lines: List[StructuredLine], is_currently_in_toc: bool = False) -> bool:
    """
    1ページ分の行リストから、そのページが「目次（TOC）ページ」であるかを複合特徴で判定する。
    """
    if not lines:
        return False

    has_explicit_toc = False
    dot_leader_count = 0
    chapter_count = 0
    leading_num_count = 0
    period_line_count = 0
    prose_line_count = 0

    for l in lines:
        t = l.text.strip()
        if not t:
            continue
        if RE_TOC_EXPLICIT.match(t) or ("目次" in t and len(t) <= 28) or ("毛くじ" in t and len(t) <= 10):
            has_explicit_toc = True
        if is_valid_toc_leader_line(t):
            dot_leader_count += 1
        if RE_CHAPTER_HEADING.match(t):
            chapter_count += 1
        if re.match(r"^[0-9０-９]{2}\s*[^\s0-9０-９]", t):
            leading_num_count += 1
        if len(t) >= 8 and "。" in t:
            period_line_count += 1
        if len(t) >= 11 and (
            "。" in t
            or "、" in t
            or any(t.endswith(p) for p in ("です", "ます", "ある", "いる", "なる", "という", "から", "ため", "よう"))
        ):
            prose_line_count += 1

    # --- 本編記事ページの除外ガード（段組み雑誌・本文ページの誤判定防止） ---
    if not has_explicit_toc:
        if period_line_count >= 3 or prose_line_count >= 10 or len(lines) >= 60:
            return False
    else:
        # 明示的な「目次」という語があっても、大量の本文文脈があり目次リーダーも章見出しもない場合は本文中の単語出現とみなす
        if period_line_count >= 6 and dot_leader_count < 2 and chapter_count < 2 and leading_num_count < 4:
            return False

    if has_explicit_toc and (dot_leader_count >= 1 or chapter_count >= 1 or leading_num_count >= 3 or period_line_count <= 2):
        return True
    if dot_leader_count >= 2 and period_line_count <= 2:
        return True
    if chapter_count >= 2 and period_line_count <= 1:
        return True
    if leading_num_count >= 5 and period_line_count <= 3:
        return True
    if (
        is_currently_in_toc
        and period_line_count <= 1
        and len(lines) <= 55
        and (chapter_count >= 1 or dot_leader_count >= 2)
    ):
        return True

    return False


def match_and_repair_with_toc(
    line_text: str, toc_entries: List[TocEntry]
) -> Optional[TocEntry]:
    """
    本編の行テキスト（またはブロック結合テキスト）と目次辞書（toc_entries）を照合し、
    一致（完全一致または高類似度ファジー一致）する TocEntry があれば返す。
    その際、片方にカギ括弧の欠落や1文字のOCR誤認識があれば相互にクリーンなテキストへ補正する。
    """
    if not toc_entries or not line_text:
        return None

    clean_cand = _deduplicate_heading_text(line_text.strip())
    if len(clean_cand) > 55 or "。" in clean_cand:
        return None

    norm_cand = normalize_for_match(clean_cand)
    norm_cand_syn = normalize_for_toc_compare(clean_cand)
    if len(norm_cand) < 2:
        return None

    best_entry: Optional[TocEntry] = None
    best_ratio = 0.0

    for entry in toc_entries:
        if not entry.norm_title:
            continue
        entry_syn = normalize_for_toc_compare(entry.title)
        if norm_cand == entry.norm_title or (len(norm_cand_syn) >= 4 and norm_cand_syn == entry_syn):
            best_entry = entry
            best_ratio = 1.0
            break

        # 章番号が含まれる場合は章番号部分が一致していることを必須とする
        m_c1 = re.match(r"^第([0-9一二三四五六七八九十百]+)[章部編]", clean_cand)
        m_c2 = re.match(r"^第([0-9一二三四五六七八九十百]+)[章部編]", entry.title)
        if (m_c1 and not m_c2) or (m_c2 and not m_c1):
            continue
        if m_c1 and m_c2 and m_c1.group(1) != m_c2.group(1):
            continue

        # "/" や "・" で区切られた複合目次項目に対して、スラッシュのない短い一般語が誤マッチするのを防ぐ
        if "/" in entry.title and "/" not in clean_cand and "●" not in clean_cand:
            if abs(len(entry.norm_title) - len(norm_cand)) >= 3:
                continue

        ratio1 = difflib.SequenceMatcher(None, norm_cand, entry.norm_title).ratio()
        ratio2 = difflib.SequenceMatcher(None, norm_cand_syn, entry_syn).ratio() if entry_syn else 0.0
        ratio = max(ratio1, ratio2)
        if ratio > best_ratio:
            best_ratio = ratio
            best_entry = entry

    threshold = 0.80 if len(norm_cand) >= 5 else 0.88
    if best_entry is not None and best_ratio >= threshold:
        # --- 目次 ⇔ 本編見出しのテキスト相互補正 ---
        toc_t = re.sub(r"^\[(?:COLUMN|コラム)\]\s*", "", best_entry.title, flags=re.IGNORECASE).strip()
        body_t = clean_cand

        toc_balanced = not _has_unclosed_brackets(toc_t) and toc_t.count("「") == toc_t.count("」")
        body_balanced = not _has_unclosed_brackets(body_t) and body_t.count("「") == body_t.count("」")

        canonical = body_t
        if toc_balanced and not body_balanced:
            canonical = toc_t
        elif body_balanced and not toc_balanced:
            canonical = body_t
        elif len(toc_t) > len(body_t) and toc_t.endswith(body_t):
            canonical = toc_t
        elif "/" in toc_t and "/" not in body_t:
            canonical = toc_t
        elif toc_balanced and body_balanced and best_ratio < 1.0:
            canonical = toc_t

        best_entry.title = canonical
        best_entry.norm_title = normalize_for_match(canonical)
        if best_entry.line_ref is not None:
            best_entry.line_ref.text = canonical
        return best_entry

    return None


def repair_and_merge_textblock_headings_with_toc(
    parsed_lines: List[StructuredLine],
    doc_ctx: DocumentContext,
) -> List[StructuredLine]:
    """
    同一 TEXTBLOCK 内の複数行タイトルについて、目次辞書照合と統合・崩れ修復を行う。
    """
    if not doc_ctx or not doc_ctx.has_toc or not doc_ctx.toc_entries or not parsed_lines:
        return parsed_lines

    tb_to_indices: Dict[int, List[int]] = {}
    for idx, l in enumerate(parsed_lines):
        if l.textblock_id >= 0 and not l.is_caption_or_note:
            tb_to_indices.setdefault(l.textblock_id, []).append(idx)

    removed_indices: Set[int] = set()

    for _tb_id, indices in tb_to_indices.items():
        if len(indices) < 2 or len(indices) > 10:
            continue

        tb_lines = [parsed_lines[i] for i in indices]
        # 本文の長文段落ブロック（句点を含む長文がある）は対象外
        if any(len(l.text) >= 18 and "。" in l.text for l in tb_lines):
            continue

        # --- Step A: ブロック内のタイトル行（または全短行）の単純結合による目次辞書照合 ---
        title_indices = [
            i for i in indices
            if ("タイトル" in parsed_lines[i].line_type or len(tb_lines) <= 4)
            and not _is_non_heading_noise(parsed_lines[i].text)
        ]
        if 2 <= len(title_indices) <= 4:
            max_title_sz = max(min(parsed_lines[i].width, parsed_lines[i].height) for i in title_indices)
            joined_text = "".join(parsed_lines[i].text.strip() for i in title_indices)
            if not (len(parsed_lines) >= 12 and max_title_sz < 14 and len(normalize_for_match(joined_text)) <= 6):
                matched_entry = match_and_repair_with_toc(joined_text, doc_ctx.toc_entries)
                if matched_entry is not None:
                    primary_idx = title_indices[0]
                    primary_line = parsed_lines[primary_idx]
                    primary_line.text = matched_entry.title
                    primary_line.heading_level = matched_entry.level
                    primary_line.line_type = "タイトル本文"
                    primary_line.width = max(parsed_lines[i].width for i in title_indices)
                    primary_line.height = max(parsed_lines[i].height for i in title_indices)
                    primary_line.starts_new_para = True
                    primary_line.ends_para = True
                    for rm_idx in title_indices[1:]:
                        removed_indices.add(rm_idx)
                    continue

        # --- Step B: 縦書き横スライス崩れ・重複OCRブロックの和文文字集合（Bag-of-CJK-Chars）照合 ---
        if all(len(l.text) <= 14 for l in tb_lines):
            block_raw = "".join(l.text for l in tb_lines)
            block_cjk = set(re.findall(r"[ぁ-んァ-ヶ一-龠]", block_raw))
            if len(block_cjk) < 5:
                continue

            best_entry: Optional[TocEntry] = None
            best_score = 0.0
            for entry in doc_ctx.toc_entries:
                clean_toc_t = re.sub(r"^\[(?:COLUMN|コラム)\]\s*", "", entry.title, flags=re.IGNORECASE).strip()
                toc_cjk = set(re.findall(r"[ぁ-んァ-ヶ一-龠]", clean_toc_t))
                if len(toc_cjk) < 6:
                    continue
                inter = len(block_cjk & toc_cjk)
                recall = inter / len(toc_cjk)
                dice = (2.0 * inter) / (len(block_cjk) + len(toc_cjk))
                if recall >= 0.85 and dice >= 0.78:
                    score = recall * 0.6 + dice * 0.4
                    if score > best_score:
                        best_score = score
                        best_entry = entry

            if best_entry is not None:
                clean_toc_t = re.sub(r"^\[(?:COLUMN|コラム)\]\s*", "", best_entry.title, flags=re.IGNORECASE).strip()
                primary_idx = indices[0]
                primary_line = parsed_lines[primary_idx]
                primary_line.text = clean_toc_t
                primary_line.heading_level = best_entry.level
                primary_line.line_type = "タイトル本文"
                primary_line.width = max(l.width for l in tb_lines)
                primary_line.height = max(l.height for l in tb_lines)
                primary_line.starts_new_para = True
                primary_line.ends_para = True
                for rm_idx in indices[1:]:
                    removed_indices.add(rm_idx)

    if not removed_indices:
        return parsed_lines

    return [l for idx, l in enumerate(parsed_lines) if idx not in removed_indices]


def _extract_toc_banner_lines(
    raw_page_lines: List[StructuredLine],
) -> Tuple[Optional[StructuredLine], List[StructuredLine]]:
    """目次ページ内の特大扉キャッチコピー行を先行抽出して H1 にまとめる。"""
    banner_lines: List[StructuredLine] = []
    remaining_lines: List[StructuredLine] = []
    for l in raw_page_lines:
        raw_t = l.text.strip()
        char_sz = min(l.width, l.height)
        if (
            char_sz >= 34
            and not is_valid_toc_leader_line(raw_t)
            and not RE_TOC_EXPLICIT.match(raw_t)
            and not RE_CHAPTER_HEADING.match(raw_t)
            and len(raw_t) <= 12
        ):
            banner_lines.append(l)
        else:
            remaining_lines.append(l)

    if not banner_lines:
        return None, remaining_lines

    banner_text = _deduplicate_heading_text("".join(b.text.strip() for b in banner_lines))
    if not banner_text:
        return None, remaining_lines

    first_b = banner_lines[0]
    banner_line = StructuredLine(
        page_idx=first_b.page_idx,
        order=first_b.order,
        text=banner_text,
        line_type="タイトル本文",
        x=first_b.x,
        y=first_b.y,
        width=max(b.width for b in banner_lines),
        height=max(b.height for b in banner_lines),
        is_vertical=first_b.is_vertical,
        heading_level=1,
        starts_new_para=True,
        ends_para=True,
    )
    return banner_line, remaining_lines


def _make_toc_header_line(base_line: StructuredLine) -> StructuredLine:
    """目次ページの「## 目次」見出し行を生成する。"""
    return StructuredLine(
        page_idx=base_line.page_idx,
        order=base_line.order,
        text="目次",
        line_type="タイトル本文",
        x=base_line.x,
        y=base_line.y,
        width=base_line.width,
        height=base_line.height,
        is_vertical=base_line.is_vertical,
        heading_level=2,
        starts_new_para=True,
        ends_para=True,
    )


def _make_toc_credit_line(base_line: StructuredLine, raw_t: str) -> StructuredLine:
    """目次ページ内のスタッフクレジット・注記行を生成する。"""
    return StructuredLine(
        page_idx=base_line.page_idx,
        order=base_line.order,
        text=raw_t,
        line_type="注記",
        x=base_line.x,
        y=base_line.y,
        width=base_line.width,
        height=base_line.height,
        is_vertical=base_line.is_vertical,
        is_caption_or_note=True,
        starts_new_para=True,
        ends_para=True,
    )


def _make_post_toc_column_line(base_line: StructuredLine, raw_t: str) -> StructuredLine:
    """目次終了後の別枠コラム・リード文行を生成する。"""
    clean_col = _deduplicate_heading_text(raw_t)
    is_sec = bool(RE_SECTION_HEADING.match(clean_col) or "タイトル" in base_line.line_type)
    return StructuredLine(
        page_idx=base_line.page_idx,
        order=base_line.order,
        text=clean_col,
        line_type=base_line.line_type,
        x=base_line.x,
        y=base_line.y,
        width=base_line.width,
        height=base_line.height,
        is_vertical=base_line.is_vertical,
        heading_level=2 if (is_sec and len(clean_col) <= 25 and "。" not in clean_col) else 0,
        textblock_id=base_line.textblock_id,
        starts_new_para=is_sec,
        ends_para=is_sec,
    )


def _register_toc_entry(
    item_str: str,
    norm_t: str,
    base_line: StructuredLine,
    toc_line: StructuredLine,
    is_chap: bool,
    existing_map: Dict[str, TocEntry],
    doc_ctx: DocumentContext,
) -> None:
    """目次項目を doc_ctx.toc_entries へ登録し、既存エントリがあれば line_ref を同期する。"""
    toc_title_clean = re.sub(r"^[0-9０-９]{2}\s*", "", item_str).strip() or item_str
    norm_clean = normalize_for_match(toc_title_clean)
    if len(norm_t) < 2:
        return
    if norm_t in existing_map:
        existing_entry = existing_map[norm_t]
        toc_line.text = existing_entry.title
        existing_entry.line_ref = toc_line
        return

    new_entry = TocEntry(
        title=toc_title_clean,
        norm_title=norm_clean if len(norm_clean) >= 2 else norm_t,
        level=1 if is_chap else 2,
        page_idx=base_line.page_idx,
        line_ref=toc_line,
    )
    existing_map[norm_t] = new_entry
    if new_entry.norm_title:
        existing_map[new_entry.norm_title] = new_entry
    doc_ctx.toc_entries.append(new_entry)


def structure_toc_page_lines(
    raw_page_lines: List[StructuredLine], doc_ctx: DocumentContext
) -> List[StructuredLine]:
    """
    目次（TOC）ページの行リストを整形する:
    - 先頭の書名（柱）と「目次」と「まえがき/はじめに」を分離
    - 目次ページ内の特大扉キャッチコピーは目次項目と区別して H1 見出しとして出力
    - 点線リーダー＋ページ番号を除去し、1行内複数項目を分割
    - 章見出しは `is_toc_chapter=True`、節項目は `is_toc_item=True` に設定
    - 最終目次項目以降の別枠コラムやスタッフクレジットを切り離す
    """
    if not raw_page_lines:
        return []

    structured: List[StructuredLine] = []
    toc_closed = False
    in_credit_block = False
    emitted_toc_header = any(p < raw_page_lines[0].page_idx for p in doc_ctx.toc_pages)

    banner_line, remaining_lines = _extract_toc_banner_lines(raw_page_lines)
    if banner_line is not None:
        structured.append(banner_line)

    rem_sizes = [min(l.width, l.height) for l in remaining_lines if min(l.width, l.height) > 0]
    toc_base_sz = float(np.median(rem_sizes)) if rem_sizes else 16.0

    existing_map: Dict[str, TocEntry] = {e.norm_title: e for e in doc_ctx.toc_entries if e.norm_title}
    seen_page_items: Set[str] = set()

    for base_line in remaining_lines:
        raw_t = base_line.text.strip()
        if not raw_t:
            continue

        # 目次終了後のスタッフクレジットや別枠コラム処理
        if toc_closed:
            if RE_CREDIT_KEYWORD.match(raw_t) or in_credit_block:
                in_credit_block = True
                structured.append(_make_toc_credit_line(base_line, raw_t))
            else:
                structured.append(_make_post_toc_column_line(base_line, raw_t))
            continue

        # クレジット表記が直接現れた場合も目次終了とみなす
        if RE_CREDIT_KEYWORD.match(raw_t):
            toc_closed = True
            in_credit_block = True
            structured.append(_make_toc_credit_line(base_line, raw_t))
            continue

        split_items = split_and_clean_toc_line(raw_t)
        if not split_items:
            continue

        for item_str in split_items:
            if not item_str:
                continue

            if RE_TOC_EXPLICIT.match(item_str) or item_str in ("毛くじ", "もくじ"):
                if not emitted_toc_header:
                    structured.append(_make_toc_header_line(base_line))
                    emitted_toc_header = True
                continue

            if _is_non_heading_noise(item_str):
                continue

            if not emitted_toc_header:
                structured.append(_make_toc_header_line(base_line))
                emitted_toc_header = True

            if toc_closed:
                is_sec = bool(RE_SECTION_HEADING.match(item_str))
                structured.append(
                    StructuredLine(
                        page_idx=base_line.page_idx,
                        order=base_line.order,
                        text=item_str,
                        line_type="タイトル本文" if is_sec else "本文",
                        x=base_line.x,
                        y=base_line.y,
                        width=base_line.width,
                        height=base_line.height,
                        is_vertical=base_line.is_vertical,
                        heading_level=2 if is_sec else 0,
                        textblock_id=base_line.textblock_id,
                        starts_new_para=True,
                        ends_para=True,
                    )
                )
                continue

            norm_t = normalize_for_match(item_str)
            if norm_t and norm_t in seen_page_items:
                continue
            if norm_t:
                seen_page_items.add(norm_t)

            is_chap = bool(
                RE_CHAPTER_HEADING.match(item_str)
                or min(base_line.width, base_line.height) >= max(toc_base_sz * 1.30, 20.0)
            )
            toc_line = StructuredLine(
                page_idx=base_line.page_idx,
                order=base_line.order,
                text=item_str,
                line_type="目次項目",
                x=base_line.x,
                y=base_line.y,
                width=base_line.width,
                height=base_line.height,
                is_vertical=base_line.is_vertical,
                is_toc_chapter=is_chap,
                is_toc_item=not is_chap,
                starts_new_para=True,
                ends_para=True,
            )
            structured.append(toc_line)

            _register_toc_entry(item_str, norm_t, base_line, toc_line, is_chap, existing_map, doc_ctx)

            if RE_TOC_CLOSING_ITEM.match(item_str):
                toc_closed = True

    return structured


@dataclass
class HeadingLineGroup:
    """同一ブロック・同レベルの見出し行を結合した中間グループ。"""

    lines: List[Any]
    text: str
    heading_level: int
    char_size: float
    order: int
    matched_toc_entry: Optional[TocEntry] = None


def group_heading_lines(
    heading_lines: Sequence[Any],
    is_sparse_page: bool,
    doc_ctx: Optional[DocumentContext] = None,
    deduplicate_fn: Optional[Callable[[str], str]] = None,
    match_toc_fn: Optional[Callable[[str, List[TocEntry]], Optional[TocEntry]]] = None,
) -> List[HeadingLineGroup]:
    """
    見出し候補行を出現順に並べ、同一 TEXTBLOCK かつ同レベル・近似フォントサイズ
    （または疎ページ）の見出し行を結合して重複除去・目次照合を行ったグループを返す。
    """
    if not heading_lines:
        return []

    dedup = deduplicate_fn or _deduplicate_heading_text
    match_toc = match_toc_fn or match_and_repair_with_toc
    sorted_lines = sorted(heading_lines, key=lambda ln: ln.order)

    groups: List[HeadingLineGroup] = []
    idx = 0
    while idx < len(sorted_lines):
        curr = sorted_lines[idx]
        g_lines = [curr]
        while (
            idx + 1 < len(sorted_lines)
            and sorted_lines[idx + 1].heading_level == curr.heading_level
            and (
                is_sparse_page
                or (
                    curr.textblock_id >= 0
                    and sorted_lines[idx + 1].textblock_id == curr.textblock_id
                    and (
                        abs(
                            min(sorted_lines[idx + 1].width, sorted_lines[idx + 1].height)
                            - min(curr.width, curr.height)
                        )
                        <= 12
                        or min(
                            min(sorted_lines[idx + 1].width, sorted_lines[idx + 1].height),
                            min(curr.width, curr.height),
                        )
                        >= 24
                    )
                )
            )
        ):
            idx += 1
            g_lines.append(sorted_lines[idx])

        parts = [gl.text.strip() for gl in g_lines if gl.text.strip()]
        joiner = (
            " "
            if is_sparse_page or any(re.search(r"[a-zA-Z0-9]$", p) for p in parts[:-1])
            else ""
        )
        g_text = dedup(joiner.join(parts))
        matched_entry: Optional[TocEntry] = None
        if doc_ctx and doc_ctx.has_toc:
            matched_entry = match_toc(g_text, doc_ctx.toc_entries)
            if matched_entry is not None:
                g_text = matched_entry.title

        max_char_sz = float(max(min(gl.width, gl.height) for gl in g_lines))
        groups.append(
            HeadingLineGroup(
                lines=g_lines,
                text=g_text,
                heading_level=curr.heading_level,
                char_size=max_char_sz,
                order=curr.order,
                matched_toc_entry=matched_entry,
            )
        )
        idx += 1

    return groups


__all__ = [
    "HeadingLineGroup",
    "clean_single_toc_item",
    "group_heading_lines",
    "is_raw_page_likely_toc",
    "is_toc_page_by_features",
    "is_valid_toc_leader_line",
    "match_and_repair_with_toc",
    "repair_and_merge_textblock_headings_with_toc",
    "split_and_clean_toc_line",
    "structure_toc_page_lines",
]
