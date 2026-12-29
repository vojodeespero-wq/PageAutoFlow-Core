"""
PageAutoFlow 比較ベンチマーク評価指標モジュール

外部依存を追加せず、標準ライブラリ + NumPy のみで以下を算出する。
- 段組み・読み順: Kendall's tau / Pairwise Order Accuracy / 正規化編集類似度 / Column Purity
- 表復元: TEDS / TEDS-Struct (Zhang-Shasha 木編集距離) / Cell F1 / 非表誤検出抑止率
- E2E 文書品質: CER / Anchor Reading Order tau / Heading F1 / Markdown 表ブロック抽出
"""
from __future__ import annotations

import html as html_lib
import re
import unicodedata
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from kkocr.builders.table_renderer_utils import _sanitize_xml_tag_case


# ---------------------------------------------------------------------------
# テキスト正規化・基本距離指標
# ---------------------------------------------------------------------------

def normalize_text(text: str, *, remove_spaces: bool = False) -> str:
    """評価用にテキストを NFKC 正規化・連続空白整理する。"""
    s = unicodedata.normalize("NFKC", text or "")
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = re.sub(r"[\u200b\u200c\u200d\ufeff]", "", s)
    if remove_spaces:
        s = re.sub(r"\s+", "", s)
    else:
        s = re.sub(r"\s+", " ", s).strip()
    return s


def levenshtein_distance(seq_a: Sequence[object], seq_b: Sequence[object]) -> int:
    """2つのシーケンス間のレーベンシュタイン編集距離を返す。"""
    n, m = len(seq_a), len(seq_b)
    if n == 0:
        return m
    if m == 0:
        return n
    if n < m:
        seq_a, seq_b = seq_b, seq_a
        n, m = m, n

    prev = list(range(m + 1))
    for i in range(1, n + 1):
        ai = seq_a[i - 1]
        cur = [i] + [0] * m
        for j in range(1, m + 1):
            cost = 0 if ai == seq_b[j - 1] else 1
            cur[j] = min(
                prev[j] + 1,      # 削除
                cur[j - 1] + 1,   # 挿入
                prev[j - 1] + cost,  # 置換
            )
        prev = cur
    return prev[m]


def normalized_edit_similarity(pred_seq: Sequence[object], gold_seq: Sequence[object]) -> float:
    """正規化編集類似度 (1 - d / max(|pred|, |gold|)) を返す。"""
    max_len = max(len(pred_seq), len(gold_seq))
    if max_len == 0:
        return 1.0
    dist = levenshtein_distance(pred_seq, gold_seq)
    return max(0.0, 1.0 - float(dist) / float(max_len))


def strip_markup_for_cer(text: str) -> str:
    """CER の公平比較のため、HTML タグおよび Markdown 構造記号（#, |, --- 等）を除去する。"""
    s = html_lib.unescape(text or "")
    s = re.sub(r"<[^>]+>", " ", s)
    cleaned_lines: List[str] = []
    for ln in s.splitlines():
        if _is_gfm_separator_line(ln):
            continue
        ln = re.sub(r"^\s*#{1,6}\s+", "", ln)
        ln = re.sub(r"^\s*>\s?", "", ln)
        ln = ln.replace("|", " ").replace("**", "").replace("__", "")
        cleaned_lines.append(ln)
    return "\n".join(cleaned_lines)


def character_error_rate(pred_text: str, gold_text: str, *, strip_markup: bool = False) -> float:
    """空白・改行を正規化除去した文字誤り率 (CER) を返す。"""
    raw_p = strip_markup_for_cer(pred_text) if strip_markup else pred_text
    raw_g = strip_markup_for_cer(gold_text) if strip_markup else gold_text
    p = normalize_text(raw_p, remove_spaces=True)
    g = normalize_text(raw_g, remove_spaces=True)
    if not g:
        return 0.0 if not p else 1.0
    return float(levenshtein_distance(p, g)) / float(len(g))


# ---------------------------------------------------------------------------
# 段組み・読み順指標
# ---------------------------------------------------------------------------

def kendall_tau(pred_ids: Sequence[str], gold_ids: Sequence[str]) -> float:
    """
    共通 ID ペアに対する Kendall's tau (-1.0〜1.0) を算出する。
    重複 ID は先頭出現を採用する。共通要素が 2 個未満の場合は完全一致なら 1.0、欠落があれば 0.0。
    """
    gold_pos: Dict[str, int] = {}
    for i, gid in enumerate(gold_ids):
        if gid not in gold_pos:
            gold_pos[gid] = i

    pred_pos: Dict[str, int] = {}
    for i, pid in enumerate(pred_ids):
        if pid not in pred_pos:
            pred_pos[pid] = i

    common = [gid for gid in gold_pos if gid in pred_pos]
    n = len(common)
    if n < 2:
        return 1.0 if (n == len(gold_pos) and len(pred_pos) == len(gold_pos)) else 0.0

    orders = [pred_pos[gid] for gid in common]
    concordant = 0
    discordant = 0
    for i in range(n):
        oi = orders[i]
        for j in range(i + 1, n):
            if oi < orders[j]:
                concordant += 1
            elif oi > orders[j]:
                discordant += 1

    total_pairs = concordant + discordant
    if total_pairs == 0:
        return 1.0
    return float(concordant - discordant) / float(total_pairs)


def pairwise_order_accuracy(pred_ids: Sequence[str], gold_ids: Sequence[str]) -> float:
    """正解全ペアのうち、予測順序で前後関係が一致（かつ両要素が存在）する割合を返す。"""
    gold_list = list(dict.fromkeys(gold_ids))
    n = len(gold_list)
    if n < 2:
        return 1.0 if all(g in pred_ids for g in gold_list) else 0.0

    pred_pos: Dict[str, int] = {}
    for i, pid in enumerate(pred_ids):
        if pid not in pred_pos:
            pred_pos[pid] = i

    correct = 0
    total = 0
    for i in range(n):
        gi = gold_list[i]
        pi = pred_pos.get(gi)
        for j in range(i + 1, n):
            total += 1
            gj = gold_list[j]
            pj = pred_pos.get(gj)
            if pi is not None and pj is not None and pi < pj:
                correct += 1
    return float(correct) / float(total) if total > 0 else 1.0


def column_purity(pred_col_map: Dict[str, int], gold_col_map: Dict[str, int]) -> float:
    """予測カラムクラスタごとの最頻正解カラム一致率 (Purity) を返す。"""
    if not gold_col_map:
        return 1.0
    clusters: Dict[int, Dict[int, int]] = {}
    matched = 0
    for item_id, g_col in gold_col_map.items():
        if item_id not in pred_col_map:
            continue
        matched += 1
        p_col = pred_col_map[item_id]
        bucket = clusters.setdefault(p_col, {})
        bucket[g_col] = bucket.get(g_col, 0) + 1

    if matched == 0:
        return 0.0
    dominant_sum = sum(max(bucket.values()) for bucket in clusters.values())
    return float(dominant_sum) / float(len(gold_col_map))


def compute_anchor_order_tau(
    pred_text: str,
    gold_anchors: Sequence[str],
) -> Tuple[float, float, int]:
    """
    出力テキスト内で各アンカー文節が最初に現れる位置から読み順 Kendall's tau と
    アンカー検出率 (recall) を算出する。
    """
    norm_pred = normalize_text(pred_text, remove_spaces=True)
    if not gold_anchors:
        return 1.0, 1.0, 0

    found: List[Tuple[int, str]] = []
    for idx, anchor in enumerate(gold_anchors):
        norm_a = normalize_text(anchor, remove_spaces=True)
        if not norm_a:
            continue
        pos = norm_pred.find(norm_a)
        if pos >= 0:
            found.append((pos, str(idx)))

    recall = float(len(found)) / float(len(gold_anchors))
    if len(found) < 2:
        return (1.0 if recall == 1.0 else 0.0), recall, len(found)

    found.sort(key=lambda item: item[0])
    pred_order = [fid for _, fid in found]
    gold_order = [str(i) for i in range(len(gold_anchors))]
    tau = kendall_tau(pred_order, gold_order)
    return tau, recall, len(found)


# ---------------------------------------------------------------------------
# 表 DOM 正規化と Zhang-Shasha 木編集距離 (TEDS / TEDS-Struct)
# ---------------------------------------------------------------------------

@dataclass
class TableTreeNode:
    """TEDS 計算用の正規化テーブル木ノード。"""

    tag: str
    colspan: int = 1
    rowspan: int = 1
    text: str = ""
    children: List["TableTreeNode"] = field(default_factory=list)

    def label(self, structure_only: bool) -> Tuple[str, int, int, str]:
        """比較用ノードラベルを返す。"""
        if structure_only:
            return (self.tag, self.colspan, self.rowspan, "")
        return (self.tag, self.colspan, self.rowspan, self.text)

    def size(self) -> int:
        """部分木ノード数を返す。"""
        return 1 + sum(ch.size() for ch in self.children)


def _split_gfm_row(line: str) -> List[str]:
    """GFM テーブルの1行をセル文字列リストへ分割する。"""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|") and not s.endswith("\\|"):
        s = s[:-1]

    cells: List[str] = []
    buf: List[str] = []
    escaped = False
    for ch in s:
        if escaped:
            buf.append(ch)
            escaped = False
        elif ch == "\\":
            escaped = True
        elif ch == "|":
            cells.append("".join(buf).strip())
            buf = []
        else:
            buf.append(ch)
    cells.append("".join(buf).strip())
    return cells


def _is_gfm_separator_line(line: str) -> bool:
    """GFM ヘッダ区切り行 (`| --- | :---: |`) であるか判定する。"""
    s = line.strip()
    if "-" not in s:
        return False
    cells = _split_gfm_row(s)
    if not cells:
        return False
    return all(bool(re.match(r"^:?-{2,}:?$", c.strip())) for c in cells)


def _parse_gfm_to_tree(gfm_text: str) -> Optional[TableTreeNode]:
    """GFM パイプ記法テーブルを正規化 TableTreeNode (table/thead/tbody/tr/td) へ変換する。"""
    raw_lines = [ln.strip() for ln in gfm_text.strip().splitlines() if ln.strip()]
    if len(raw_lines) < 2 or not _is_gfm_separator_line(raw_lines[1]):
        return None

    header_cells = _split_gfm_row(raw_lines[0])
    num_cols = max(1, len(header_cells))
    body_rows: List[List[str]] = []
    for ln in raw_lines[2:]:
        if "|" not in ln:
            break
        row = _split_gfm_row(ln)
        if len(row) < num_cols:
            row.extend([""] * (num_cols - len(row)))
        elif len(row) > num_cols:
            row = row[:num_cols]
        body_rows.append(row)

    def _clean_cell(txt: str) -> str:
        t = re.sub(r"<br\s*/?>", " ", txt, flags=re.IGNORECASE)
        t = re.sub(r"<[^>]+>", "", t)
        return normalize_text(html_lib.unescape(t), remove_spaces=True)

    thead = TableTreeNode(
        tag="thead",
        children=[
            TableTreeNode(
                tag="tr",
                children=[
                    TableTreeNode(tag="td", text=_clean_cell(c))
                    for c in header_cells[:num_cols]
                ],
            )
        ],
    )
    tbody = TableTreeNode(
        tag="tbody",
        children=[
            TableTreeNode(
                tag="tr",
                children=[TableTreeNode(tag="td", text=_clean_cell(c)) for c in row],
            )
            for row in body_rows
        ],
    )
    return TableTreeNode(tag="table", children=[thead, tbody])


def _extract_element_text(elem: ET.Element) -> str:
    """セル要素内のテキスト（<br>は空白扱い）を抽出・正規化する。"""
    parts: List[str] = []
    if elem.text:
        parts.append(elem.text)
    for child in list(elem):
        ctag = str(child.tag).split("}")[-1].lower()
        if ctag == "br":
            parts.append(" ")
        elif ctag == "img":
            alt = child.attrib.get("alt", "")
            if alt:
                parts.append(alt)
        else:
            parts.append(_extract_element_text(child))
        if child.tail:
            parts.append(child.tail)
    return normalize_text("".join(parts), remove_spaces=True)


def _parse_int_span(val: Optional[str]) -> int:
    """rowspan/colspan 属性値を正の整数へ安全に変換する。"""
    if not val:
        return 1
    try:
        return max(1, min(100, int(val.strip())))
    except ValueError:
        return 1


def _parse_html_to_tree(html_text: str) -> Optional[TableTreeNode]:
    """HTML <table> 文字列を正規化 TableTreeNode (table/thead/tbody/tr/td) へ変換する。"""
    cleaned = _sanitize_xml_tag_case(html_text.strip())
    # HTML の未閉じ <br> や &nbsp; を XML 互換へ正規化
    cleaned = cleaned.replace("&nbsp;", " ")
    cleaned = re.sub(r"<br\s*(?<!/)>", "<br/>", cleaned, flags=re.IGNORECASE)
    # 最初と最後の <table> 要素を切り出す
    m = re.search(r"<table\b[^>]*>.*</table>", cleaned, flags=re.IGNORECASE | re.DOTALL)
    if not m:
        return None
    snippet = m.group(0)
    try:
        root = ET.fromstring(snippet)
    except ET.ParseError:
        return None

    thead_rows: List[TableTreeNode] = []
    tbody_rows: List[TableTreeNode] = []

    def _build_tr(tr_elem: ET.Element) -> Tuple[TableTreeNode, bool]:
        cells: List[TableTreeNode] = []
        has_th = False
        has_td = False
        for cell in list(tr_elem):
            ctag = str(cell.tag).split("}")[-1].lower()
            if ctag not in ("th", "td"):
                continue
            if ctag == "th":
                has_th = True
            else:
                has_td = True
            # TEDS では th/td の差異を構造誤差とみなさないよう td へ統一する
            cells.append(
                TableTreeNode(
                    tag="td",
                    colspan=_parse_int_span(cell.attrib.get("colspan")),
                    rowspan=_parse_int_span(cell.attrib.get("rowspan")),
                    text=_extract_element_text(cell),
                )
            )
        return TableTreeNode(tag="tr", children=cells), (has_th and not has_td)

    for child in list(root):
        tag = str(child.tag).split("}")[-1].lower()
        if tag == "thead":
            for sub in list(child):
                if str(sub.tag).split("}")[-1].lower() == "tr":
                    tr_node, _ = _build_tr(sub)
                    if tr_node.children:
                        thead_rows.append(tr_node)
        elif tag in ("tbody", "tfoot"):
            for sub in list(child):
                if str(sub.tag).split("}")[-1].lower() == "tr":
                    tr_node, _ = _build_tr(sub)
                    if tr_node.children:
                        tbody_rows.append(tr_node)
        elif tag == "tr":
            tr_node, is_header_tr = _build_tr(child)
            if not tr_node.children:
                continue
            if is_header_tr and not tbody_rows:
                thead_rows.append(tr_node)
            else:
                tbody_rows.append(tr_node)

    # thead がなく tbody だけの場合、構造統一のためそのまま tbody を持つ（先頭昇格は行わない）
    children: List[TableTreeNode] = []
    if thead_rows:
        children.append(TableTreeNode(tag="thead", children=thead_rows))
    if tbody_rows:
        children.append(TableTreeNode(tag="tbody", children=tbody_rows))
    return TableTreeNode(tag="table", children=children)


def parse_table_to_normalized_tree(table_str: str) -> Optional[TableTreeNode]:
    """GFM パイプ表または HTML <table> 文字列を正規化 TableTreeNode へ変換する。"""
    if not table_str or not table_str.strip():
        return None
    s = table_str.strip()
    if "<table" in s.lower():
        return _parse_html_to_tree(s)
    return _parse_gfm_to_tree(s)


def _postorder_index(root: TableTreeNode) -> Tuple[List[TableTreeNode], List[int], List[int]]:
    """Zhang-Shasha 法用の後行順ノード配列・最左葉配列・keyroot 配列を構築する。"""
    nodes: List[TableTreeNode] = []
    leftmost: List[int] = []
    keyroots: List[int] = []

    def _walk(node: TableTreeNode, is_keyroot: bool) -> int:
        first_leaf: Optional[int] = None
        for idx, ch in enumerate(node.children):
            ch_lm = _walk(ch, is_keyroot=(idx > 0))
            if first_leaf is None:
                first_leaf = ch_lm
        cur_idx = len(nodes)
        nodes.append(node)
        lm = cur_idx if first_leaf is None else first_leaf
        leftmost.append(lm)
        if is_keyroot:
            keyroots.append(cur_idx)
        return lm

    _walk(root, is_keyroot=True)
    return nodes, leftmost, keyroots


def _node_rename_cost(a: TableTreeNode, b: TableTreeNode, structure_only: bool) -> float:
    """2ノード間の置換コストを返す（PubTabNet TEDS 準拠）。"""
    if a.tag != b.tag:
        return 1.0
    if a.tag != "td":
        return 0.0
    if a.colspan != b.colspan or a.rowspan != b.rowspan:
        return 1.0
    if structure_only:
        return 0.0
    if a.text == b.text:
        return 0.0
    max_len = max(len(a.text), len(b.text))
    if max_len == 0:
        return 0.0
    return float(levenshtein_distance(a.text, b.text)) / float(max_len)


def _tree_edit_distance(root_a: TableTreeNode, root_b: TableTreeNode, structure_only: bool) -> float:
    """Zhang-Shasha アルゴリズムで順序付き木編集距離を厳密計算する。"""
    nodes_a, lm_a, kr_a = _postorder_index(root_a)
    nodes_b, lm_b, kr_b = _postorder_index(root_b)
    na, nb = len(nodes_a), len(nodes_b)
    td = [[0.0] * (nb + 1) for _ in range(na + 1)]

    def _forestdist(i: int, j: int) -> None:
        li = lm_a[i]
        lj = lm_b[j]
        rows = i - li + 2
        cols = j - lj + 2
        fd = [[0.0] * cols for _ in range(rows)]
        for r in range(1, rows):
            fd[r][0] = fd[r - 1][0] + 1.0
        for c in range(1, cols):
            fd[0][c] = fd[0][c - 1] + 1.0

        for r in range(1, rows):
            a_idx = li + r - 1
            a_lm = lm_a[a_idx]
            for c in range(1, cols):
                b_idx = lj + c - 1
                b_lm = lm_b[b_idx]
                if a_lm == li and b_lm == lj:
                    cost = _node_rename_cost(nodes_a[a_idx], nodes_b[b_idx], structure_only)
                    val = min(
                        fd[r - 1][c] + 1.0,
                        fd[r][c - 1] + 1.0,
                        fd[r - 1][c - 1] + cost,
                    )
                    fd[r][c] = val
                    td[a_idx + 1][b_idx + 1] = val
                else:
                    r_prev = a_lm - li
                    c_prev = b_lm - lj
                    fd[r][c] = min(
                        fd[r - 1][c] + 1.0,
                        fd[r][c - 1] + 1.0,
                        fd[r_prev][c_prev] + td[a_idx + 1][b_idx + 1],
                    )

    for i in kr_a:
        for j in kr_b:
            _forestdist(i, j)
    return td[na][nb]


def compute_teds(
    pred_table_str: str,
    gold_table_str: str,
    *,
    structure_only: bool = False,
) -> float:
    """
    TEDS (Tree-Edit-Distance-based Similarity) を算出する (0.0〜1.0)。
    予測が空またはパース不能な場合は 0.0 を返す。
    """
    gold_tree = parse_table_to_normalized_tree(gold_table_str)
    if gold_tree is None:
        return 1.0 if not pred_table_str.strip() else 0.0
    pred_tree = parse_table_to_normalized_tree(pred_table_str)
    if pred_tree is None:
        return 0.0

    dist = _tree_edit_distance(pred_tree, gold_tree, structure_only=structure_only)
    denom = float(max(pred_tree.size(), gold_tree.size()))
    if denom <= 0.0:
        return 1.0
    return max(0.0, 1.0 - dist / denom)


def _expand_tree_to_cells(tree: Optional[TableTreeNode]) -> List[Tuple[int, int, int, int, str]]:
    """正規化 TableTreeNode を (row, col, rowspan, colspan, norm_text) 集合へ展開する。"""
    if tree is None:
        return []
    occupied: set[Tuple[int, int]] = set()
    cells: List[Tuple[int, int, int, int, str]] = []
    r_idx = 0
    for section in tree.children:
        for tr in section.children:
            c_idx = 0
            for td in tr.children:
                while (r_idx, c_idx) in occupied:
                    c_idx += 1
                rs = td.rowspan
                cs = td.colspan
                for dr in range(rs):
                    for dc in range(cs):
                        occupied.add((r_idx + dr, c_idx + dc))
                cells.append((r_idx, c_idx, rs, cs, td.text))
                c_idx += cs
            r_idx += 1
    return cells


def compute_cell_f1(pred_table_str: str, gold_table_str: str) -> Dict[str, float]:
    """(row, col, rowspan, colspan, norm_text) 一致による Cell F1 と Span Accuracy を返す。"""
    gold_cells = _expand_tree_to_cells(parse_table_to_normalized_tree(gold_table_str))
    pred_cells = _expand_tree_to_cells(parse_table_to_normalized_tree(pred_table_str))

    if not gold_cells:
        f1 = 1.0 if not pred_cells else 0.0
        return {"precision": f1, "recall": f1, "f1": f1, "span_acc": f1}
    if not pred_cells:
        return {"precision": 0.0, "recall": 0.0, "f1": 0.0, "span_acc": 0.0}

    gold_set = set(gold_cells)
    pred_set = set(pred_cells)
    tp = len(gold_set & pred_set)
    prec = float(tp) / float(len(pred_set))
    rec = float(tp) / float(len(gold_set))
    f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

    gold_spans = [(r, c, rs, cs) for r, c, rs, cs, _ in gold_cells if rs > 1 or cs > 1]
    if gold_spans:
        pred_spans = {(r, c, rs, cs) for r, c, rs, cs, _ in pred_cells}
        span_hits = sum(1 for sp in gold_spans if sp in pred_spans)
        span_acc = float(span_hits) / float(len(gold_spans))
    else:
        span_acc = 1.0

    return {"precision": prec, "recall": rec, "f1": f1, "span_acc": span_acc}


# ---------------------------------------------------------------------------
# Markdown からの表・見出し抽出（Track B E2E 評価用）
# ---------------------------------------------------------------------------

def extract_tables_from_markdown(md_text: str) -> List[str]:
    """Markdown テキストから HTML <table> ブロックおよび GFM パイプ表を順序通りに抽出する。"""
    tables: List[Tuple[int, str]] = []
    # HTML <table> ブロック
    for m in re.finditer(r"<table\b[^>]*>.*?</table>", md_text, flags=re.IGNORECASE | re.DOTALL):
        tables.append((m.start(), m.group(0).strip()))

    # HTML <table> 内をマスクして GFM 表を探索
    masked = re.sub(
        r"<table\b[^>]*>.*?</table>",
        lambda m: "\n" * m.group(0).count("\n"),
        md_text,
        flags=re.IGNORECASE | re.DOTALL,
    )
    lines = masked.splitlines()
    offset = 0
    i = 0
    while i < len(lines):
        if i + 1 < len(lines) and "|" in lines[i] and _is_gfm_separator_line(lines[i + 1]):
            start_pos = offset
            block = [lines[i], lines[i + 1]]
            j = i + 2
            while j < len(lines) and lines[j].strip() and "|" in lines[j]:
                block.append(lines[j])
                j += 1
            tables.append((start_pos, "\n".join(block)))
            for k in range(i, j):
                offset += len(lines[k]) + 1
            i = j
            continue
        offset += len(lines[i]) + 1
        i += 1

    tables.sort(key=lambda item: item[0])
    return [t for _, t in tables]


def extract_headings_from_markdown(md_text: str) -> List[Tuple[int, str]]:
    """Markdown テキストから (level, normalized_text) の見出し一覧を抽出する。"""
    headings: List[Tuple[int, str]] = []
    for ln in md_text.splitlines():
        m = re.match(r"^(#{1,6})\s+(.+?)\s*$", ln)
        if m:
            lvl = len(m.group(1))
            txt = normalize_text(m.group(2), remove_spaces=True)
            if txt:
                headings.append((lvl, txt))
    return headings


def compute_heading_f1(
    pred_headings: Sequence[Tuple[int, str]],
    gold_headings: Sequence[Tuple[int, str]],
) -> Dict[str, float]:
    """見出しテキスト検出（階層不問および階層厳密一致）の F1 を算出する。"""
    if not gold_headings:
        f1 = 1.0 if not pred_headings else 0.0
        return {"text_f1": f1, "exact_level_f1": f1, "recall": f1, "precision": f1}
    if not pred_headings:
        return {"text_f1": 0.0, "exact_level_f1": 0.0, "recall": 0.0, "precision": 0.0}

    gold_texts = [t for _, t in gold_headings]
    pred_texts = [t for _, t in pred_headings]

    matched_gold = set()
    matched_pred = set()
    for pi, pt in enumerate(pred_texts):
        for gi, gt in enumerate(gold_texts):
            if gi in matched_gold:
                continue
            if pt == gt or (len(gt) >= 4 and (gt in pt or pt in gt)):
                sim = normalized_edit_similarity(pt, gt)
                if sim >= 0.7 or pt == gt:
                    matched_gold.add(gi)
                    matched_pred.add(pi)
                    break

    tp = len(matched_gold)
    prec = float(tp) / float(len(pred_texts))
    rec = float(tp) / float(len(gold_texts))
    text_f1 = (2.0 * prec * rec / (prec + rec)) if (prec + rec) > 0 else 0.0

    # 階層レベル一致 F1
    gold_lvl_set = set(gold_headings)
    pred_lvl_set = set(pred_headings)
    tp_lvl = len(gold_lvl_set & pred_lvl_set)
    p_lvl = float(tp_lvl) / float(len(pred_lvl_set))
    r_lvl = float(tp_lvl) / float(len(gold_lvl_set))
    exact_f1 = (2.0 * p_lvl * r_lvl / (p_lvl + r_lvl)) if (p_lvl + r_lvl) > 0 else 0.0

    return {
        "text_f1": text_f1,
        "exact_level_f1": exact_f1,
        "recall": rec,
        "precision": prec,
    }
