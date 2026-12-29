"""
PageAutoFlow 多段組・読み順復元エンジン (H-XYCut++: Hybrid Hierarchical Mask XY-Cut for CJK)

純粋 Python + NumPy のみで構成される独自実装。
以下の 5 段階パイプラインにより、横書き任意 K 段組・段抜き見出し・入れ子段組・
非対称サイドバー・見開き内多段組・縦書き上下段組の論理読み順を復元し、
各行へ所属カラム ID (`column_id`) とカラム外接矩形 (`column_bbox`) を付与する。

  Stage 1: 見開き先行分割 (Spread Pre-Split) + 下部貫通バナー救済 + 片側再帰
  Stage 2: 表原子化保護 (Atomic Table Shielding)
  Stage 3: Soft Projection & 動的 Pre-Mask 抽出（跨ぎ要素・継続行の退避）
  Stage 4: 適応的再帰 XY / YX-Cut（任意 K 段組・入れ子・縦書き上下段組）
  Stage 5: Pre-Mask 要素の幾何的再挿入 & カラム ID / BBox 付与
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np

if TYPE_CHECKING:
    from kkocr.md_layout_types import StructuredLine, XmlLayoutBlock

# 再帰分割の最大深さ
_MAX_RECURSION_DEPTH = 8
# 1D Soft Projection のビン幅 (px)
_PROJ_BIN_W = 2.0


@dataclass
class _LayoutNode:
    """XY-Cut 処理用のレイアウト要素ノード（単一行または原子化された表クラスタ）"""

    lines: List["StructuredLine"]
    x1: float
    y1: float
    x2: float
    y2: float
    is_atomic_table: bool = False

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def cx(self) -> float:
        return (self.x1 + self.x2) * 0.5

    @property
    def cy(self) -> float:
        return (self.y1 + self.y2) * 0.5

    @property
    def bbox(self) -> Tuple[float, float, float, float]:
        return (self.x1, self.y1, self.x2, self.y2)


def _node_from_line(line: "StructuredLine") -> _LayoutNode:
    """StructuredLine 1行から _LayoutNode を生成する。"""
    x1 = float(line.x)
    y1 = float(line.y)
    return _LayoutNode(
        lines=[line],
        x1=x1,
        y1=y1,
        x2=x1 + float(max(0, line.width)),
        y2=y1 + float(max(0, line.height)),
        is_atomic_table=False,
    )


def _atomic_node_from_lines(lines: List["StructuredLine"]) -> _LayoutNode:
    """複数の表セル行から 1 つの原子化表ノードを生成する。"""
    x1 = min(float(l.x) for l in lines)
    y1 = min(float(l.y) for l in lines)
    x2 = max(float(l.x + max(0, l.width)) for l in lines)
    y2 = max(float(l.y + max(0, l.height)) for l in lines)
    return _LayoutNode(
        lines=list(lines),
        x1=x1,
        y1=y1,
        x2=x2,
        y2=y2,
        is_atomic_table=True,
    )


def _bbox_of_lines(lines: Sequence["StructuredLine"]) -> Tuple[float, float, float, float]:
    """行リストの外接矩形 (x1, y1, x2, y2) を計算する。"""
    if not lines:
        return (0.0, 0.0, 0.0, 0.0)
    x1 = min(float(l.x) for l in lines)
    y1 = min(float(l.y) for l in lines)
    x2 = max(float(l.x + max(0, l.width)) for l in lines)
    y2 = max(float(l.y + max(0, l.height)) for l in lines)
    return (x1, y1, x2, y2)


def _bbox_of_nodes(nodes: Sequence[_LayoutNode]) -> Tuple[float, float, float, float]:
    """ノードリストの外接矩形 (x1, y1, x2, y2) を計算する。"""
    if not nodes:
        return (0.0, 0.0, 0.0, 0.0)
    return (
        min(n.x1 for n in nodes),
        min(n.y1 for n in nodes),
        max(n.x2 for n in nodes),
        max(n.y2 for n in nodes),
    )


def _median_line_height(lines: Sequence["StructuredLine"]) -> float:
    """横書き行の高さ中央値を返す。"""
    hs = [float(l.height) for l in lines if l.height > 0]
    return float(np.median(hs)) if hs else 20.0


def _median_char_width(lines: Sequence["StructuredLine"]) -> float:
    """縦書き行の幅（文字幅）中央値を返す。"""
    ws = [float(l.width) for l in lines if l.width > 0]
    return float(np.median(ws)) if ws else 24.0


# ---------------------------------------------------------------------------
# 基本整列・帯グルーピング・カラム指標解析
# ---------------------------------------------------------------------------

def _sort_lines_horizontal(lines: List["StructuredLine"]) -> List["StructuredLine"]:
    """横書き行リストを物理的な読み順（同一 Y 帯内は X 昇順、帯間は Y 昇順）で整列する。"""
    if len(lines) <= 1:
        return list(lines)

    med_h = _median_line_height(lines)
    y_tol = max(6.0, med_h * 0.45)

    by_cy = sorted(lines, key=lambda l: (l.y + l.height * 0.5, l.x))
    bands: List[List["StructuredLine"]] = []
    band_anchor_cy = 0.0

    for line in by_cy:
        cy = line.y + line.height * 0.5
        if not bands or (cy - band_anchor_cy) > y_tol:
            bands.append([line])
            band_anchor_cy = cy
        else:
            bands[-1].append(line)

    result: List["StructuredLine"] = []
    for band in bands:
        band.sort(key=lambda l: (l.x, l.y))
        result.extend(band)
    return result


def _sort_lines_vertical(
    lines: List["StructuredLine"], med_char_w: Optional[float] = None
) -> List["StructuredLine"]:
    """縦書き行リストを右→左（X 中心降順）、同一 X 帯内は上→下（Y 昇順）で整列する。"""
    if len(lines) <= 1:
        return list(lines)

    if med_char_w is None:
        med_char_w = _median_char_width(lines)
    x_tol = max(6.0, med_char_w * 0.45)

    by_cx_desc = sorted(lines, key=lambda l: (-(l.x + l.width * 0.5), l.y))
    bands: List[List["StructuredLine"]] = []
    band_anchor_cx = 0.0

    for line in by_cx_desc:
        cx = line.x + line.width * 0.5
        if not bands or abs(band_anchor_cx - cx) > x_tol:
            bands.append([line])
            band_anchor_cx = cx
        else:
            bands[-1].append(line)

    result: List["StructuredLine"] = []
    for band in bands:
        band.sort(key=lambda l: (l.y, -(l.x + l.width * 0.5)))
        result.extend(band)
    return result


def _group_lines_by_y(
    lines: Sequence["StructuredLine"], y_tol: float
) -> List[Tuple[float, List["StructuredLine"]]]:
    """行リストを中心 Y 座標の近接度 (y_tol) ごとに Y 帯へグルーピングする。"""
    ordered = sorted(lines, key=lambda l: l.y + l.height * 0.5)
    groups: List[Tuple[float, List["StructuredLine"]]] = []
    for l in ordered:
        cy = l.y + l.height * 0.5
        if not groups or (cy - groups[-1][0]) > y_tol:
            groups.append((cy, [l]))
        else:
            groups[-1][1].append(l)
    return groups


def _group_lines_by_x_desc(
    lines: Sequence["StructuredLine"], x_tol: float
) -> List[Tuple[float, List["StructuredLine"]]]:
    """縦書き行リストを中心 X 座標降順で X 帯へグルーピングする。"""
    ordered = sorted(lines, key=lambda l: -(l.x + l.width * 0.5))
    groups: List[Tuple[float, List["StructuredLine"]]] = []
    for l in ordered:
        cx = l.x + l.width * 0.5
        if not groups or abs(groups[-1][0] - cx) > x_tol:
            groups.append((cx, [l]))
        else:
            groups[-1][1].append(l)
    return groups


def _analyze_column_side(
    side_lines: Sequence["StructuredLine"],
    side_bands: Sequence[Tuple[float, List["StructuredLine"]]],
    med_h: float,
) -> Dict[str, float | bool]:
    """片側領域のカラム独立性（単列性・左端揃え・散文らしさ）を指標化する。"""
    total = len(side_lines)
    if total == 0:
        return {
            "is_single_col": True,
            "multi_band_count": 0.0,
            "left_aligned_ratio": 0.0,
            "prose_ratio": 0.0,
            "has_prose": False,
            "avg_chars": 0.0,
            "is_prose_col": False,
        }

    multi_band_count = sum(1 for _, band in side_bands if len(band) >= 2)
    is_single_col = multi_band_count == 0

    xs = sorted(l.x for l in side_lines)
    med_x = xs[len(xs) // 2]
    align_tol = max(16.0, med_h * 1.0)
    aligned_count = sum(1 for l in side_lines if abs(l.x - med_x) <= align_tol)
    left_aligned_ratio = aligned_count / total

    # 短い名詞句や「移動、歩行」「Food preparation」等の表セルを散文と誤認しないよう最低文字数を要求する
    prose_count = sum(
        1
        for l in side_lines
        if (
            len(l.text.strip()) >= 18
            or ("。" in l.text and len(l.text.strip()) >= 10)
            or ("、" in l.text and len(l.text.strip()) >= 12)
        )
    )
    prose_ratio = prose_count / total
    avg_chars = sum(len(l.text.strip()) for l in side_lines) / total
    is_prose_col = is_single_col and avg_chars >= 11.0 and (prose_ratio >= 0.35 or avg_chars >= 15.0)

    return {
        "is_single_col": is_single_col,
        "multi_band_count": float(multi_band_count),
        "left_aligned_ratio": left_aligned_ratio,
        "prose_ratio": prose_ratio,
        "has_prose": prose_count > 0,
        "avg_chars": avg_chars,
        "is_prose_col": is_prose_col,
    }


def _flatten_nodes_lines(nodes: Sequence[_LayoutNode]) -> List["StructuredLine"]:
    """ノード列に含まれる全 StructuredLine を展開する。"""
    out: List["StructuredLine"] = []
    for n in nodes:
        out.extend(n.lines)
    return out


# ---------------------------------------------------------------------------
# Stage 3 用: Soft Projection (1D NumPy 射影, ビン幅 2px)
# ---------------------------------------------------------------------------

def _compute_soft_x_projection(
    nodes: Sequence[_LayoutNode],
    rx1: float,
    rx2: float,
    med_h: float,
    bin_w: float = _PROJ_BIN_W,
) -> np.ndarray:
    """
    左右端に Soft Margin Shrink `min(w*0.08, med_h*0.25, 6.0)` を適用して
    1D X 射影ヒストグラムを計算する（0/-2/-4px 微小接触・重複を吸収）。
    """
    rw = max(bin_w, rx2 - rx1)
    n_bins = max(1, int(np.ceil(rw / bin_w)))
    proj = np.zeros(n_bins, dtype=np.int32)

    for node in nodes:
        if node.width <= 0:
            continue
        shrink = min(node.width * 0.08, med_h * 0.25, 6.0)
        s = node.x1 + shrink
        e = node.x2 - shrink
        if e <= s:
            s = node.cx - 0.5
            e = node.cx + 0.5
        b1 = max(0, min(n_bins - 1, int(np.floor((s - rx1) / bin_w))))
        b2 = max(b1 + 1, min(n_bins, int(np.ceil((e - rx1) / bin_w))))
        proj[b1:b2] += 1

    return proj


def _compute_soft_y_projection(
    nodes: Sequence[_LayoutNode],
    ry1: float,
    ry2: float,
    med_size: float,
    bin_w: float = _PROJ_BIN_W,
) -> np.ndarray:
    """上下端に Soft Margin Shrink を適用して 1D Y 射影ヒストグラムを計算する。"""
    rh = max(bin_w, ry2 - ry1)
    n_bins = max(1, int(np.ceil(rh / bin_w)))
    proj = np.zeros(n_bins, dtype=np.int32)

    for node in nodes:
        if node.height <= 0:
            continue
        shrink = min(node.height * 0.08, med_size * 0.25, 6.0)
        s = node.y1 + shrink
        e = node.y2 - shrink
        if e <= s:
            s = node.cy - 0.5
            e = node.cy + 0.5
        b1 = max(0, min(n_bins - 1, int(np.floor((s - ry1) / bin_w))))
        b2 = max(b1 + 1, min(n_bins, int(np.ceil((e - ry1) / bin_w))))
        proj[b1:b2] += 1

    return proj


def _extract_gap_runs(
    proj: np.ndarray,
    origin: float,
    bin_w: float,
    min_gap_px: float,
    max_density: int = 0,
) -> List[Tuple[float, float]]:
    """
    1D 射影配列から、先頭〜末尾の非ゼロ範囲内にある密度 <= max_density の連続区間を抽出し、
    [(中央座標, 幅px), ...] のリストを返す。
    """
    non_zero = np.where(proj > max_density)[0]
    if len(non_zero) < 2:
        return []

    start_idx = int(non_zero[0])
    end_idx = int(non_zero[-1])
    gaps: List[Tuple[float, float]] = []
    run_start: Optional[int] = None

    for b in range(start_idx, end_idx + 1):
        if proj[b] <= max_density:
            if run_start is None:
                run_start = b
        else:
            if run_start is not None:
                gap_px = (b - run_start) * bin_w
                if gap_px >= min_gap_px:
                    mid = origin + (run_start + b) * 0.5 * bin_w
                    gaps.append((mid, gap_px))
                run_start = None

    return gaps


# ---------------------------------------------------------------------------
# Stage 1: 見開き先行分割 (Spread Pre-Split)
# ---------------------------------------------------------------------------

def _is_center_spanning_horizontal_line(line: "StructuredLine", page_w: int) -> bool:
    """ページ中央帯 (0.45W..0.55W) を真に跨ぐ横書き要素かを判定する。"""
    if page_w <= 0 or line.width <= 0:
        return False
    x1 = float(line.x)
    x2 = float(line.x + line.width)
    if not (x1 < page_w * 0.48 and x2 > page_w * 0.52):
        return False
    if x1 < page_w * 0.38 and x2 > page_w * 0.62:
        return True
    if line.width >= page_w * 0.35 and x1 < page_w * 0.45 and x2 > page_w * 0.55:
        return True
    line_cx = (x1 + x2) * 0.5
    is_centered = abs(line_cx - page_w * 0.5) <= page_w * 0.12
    if (line.heading_level > 0 or "タイトル" in line.line_type) and (
        x1 < page_w * 0.42 or is_centered
    ):
        return True
    return False


def _find_spread_center_split_x(
    lines: List["StructuredLine"], page_w: int, is_vertical: bool
) -> float:
    """見開き中央帯 (0.45W..0.55W) 内で最適な分割 X 座標を探索する（既定: 0.50W）。"""
    nodes = [_node_from_line(l) for l in lines]
    med_h = _median_char_width(lines) if is_vertical else _median_line_height(lines)
    proj = _compute_soft_x_projection(nodes, 0.0, float(page_w), med_h, _PROJ_BIN_W)

    lo_b = max(0, int(np.floor((page_w * 0.45) / _PROJ_BIN_W)))
    hi_b = min(len(proj), int(np.ceil((page_w * 0.55) / _PROJ_BIN_W)))
    if hi_b <= lo_b:
        return page_w * 0.50

    sub = proj[lo_b:hi_b]
    min_val = int(np.min(sub))
    min_bins = np.where(sub == min_val)[0] + lo_b
    # 中央 (0.50W) に最も近い最小密度連続区間の中央を選ぶ
    center_bin = (page_w * 0.50) / _PROJ_BIN_W
    best_bin = min(min_bins, key=lambda b: abs(b - center_bin))
    # best_bin を含む連続 min_val 区間の中点を返す
    s = int(best_bin)
    e = int(best_bin)
    while s > lo_b and proj[s - 1] == min_val:
        s -= 1
    while e + 1 < hi_b and proj[e + 1] == min_val:
        e += 1
    return (s + e + 1) * 0.5 * _PROJ_BIN_W


def _extract_spread_bottom_banner(
    lines: List["StructuredLine"], split_x: float, page_h: int
) -> Tuple[List["StructuredLine"], List["StructuredLine"]]:
    """
    横書き見開きページの下部貫通バナー（y >= 0.86H かつ同一 Y 帯 ±14px で左右両側に存在）を分離する。
    戻り値: (バナーを除いた本体行, バナー行リスト[左→右])
    """
    bottom_thresh = page_h * 0.86
    bottom_candidates = [l for l in lines if l.y >= bottom_thresh]
    left_bottom = [l for l in bottom_candidates if (l.x + l.width * 0.5) < split_x]
    right_bottom = [l for l in bottom_candidates if (l.x + l.width * 0.5) >= split_x]

    banner_lines: List["StructuredLine"] = []
    banner_ids: Set[int] = set()
    if left_bottom and right_bottom:
        for lb in sorted(left_bottom, key=lambda item: (item.y, item.x)):
            matched_rb = [
                rb for rb in right_bottom if abs(rb.y - lb.y) <= 14 and id(rb) not in banner_ids
            ]
            if matched_rb:
                banner_lines.append(lb)
                banner_ids.add(id(lb))
                for rb in sorted(matched_rb, key=lambda item: item.x):
                    banner_lines.append(rb)
                    banner_ids.add(id(rb))

    remaining = [l for l in lines if id(l) not in banner_ids]
    return remaining, banner_lines


# ---------------------------------------------------------------------------
# Stage 2: 表原子化保護 (Atomic Table Shielding)
# ---------------------------------------------------------------------------

def _is_line_inside_rect(
    line: "StructuredLine", rect: Tuple[float, float, float, float], min_overlap: float = 0.50
) -> bool:
    """行矩形が指定矩形に中心一致または面積比 >= min_overlap で含まれるか判定する。"""
    if line.width <= 0 or line.height <= 0:
        return False
    rx1, ry1, rx2, ry2 = rect
    cx = line.x + line.width * 0.5
    cy = line.y + line.height * 0.5
    if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
        return True
    ix1, iy1 = max(float(line.x), rx1), max(float(line.y), ry1)
    ix2, iy2 = min(float(line.x + line.width), rx2), min(float(line.y + line.height), ry2)
    if ix2 > ix1 and iy2 > iy1:
        inter = (ix2 - ix1) * (iy2 - iy1)
        return (inter / float(line.width * line.height)) >= min_overlap
    return False


def _collect_xml_table_shield_nodes(
    lines: Sequence["StructuredLine"],
    table_blocks: Sequence["XmlLayoutBlock"],
    y_tol: float,
) -> Tuple[List[_LayoutNode], Set[int]]:
    """XML 明示 `<BLOCK TYPE="表組">` 内の複数列セル群を原子ノード化する。"""
    shielded_ids: Set[int] = set()
    nodes: List[_LayoutNode] = []
    for tb in table_blocks:
        tb_lines = [l for l in lines if id(l) not in shielded_ids and _is_line_inside_rect(l, tb.bbox)]
        if len(tb_lines) < 2:
            continue
        tb_bands = _group_lines_by_y(tb_lines, y_tol)
        multi_cell_bands = sum(1 for _, b in tb_bands if len(b) >= 2)
        # DEIM による通常散文ブロック誤爆ガード: 複数セル行が2行以上ある場合のみ原子化
        if multi_cell_bands >= 2:
            nodes.append(_atomic_node_from_lines(tb_lines))
            for l in tb_lines:
                shielded_ids.add(id(l))
    return nodes, shielded_ids


def _find_pure_table_runs(
    all_bands: Sequence[Tuple[float, List["StructuredLine"]]],
) -> List[Tuple[int, int]]:
    """3行以上連続する複数セル Y 帯の区間リストを返す。"""
    runs: List[Tuple[int, int]] = []
    run_start_idx: Optional[int] = None
    for idx, (_, band) in enumerate(all_bands):
        if len(band) >= 2:
            if run_start_idx is None:
                run_start_idx = idx
        elif run_start_idx is not None:
            if idx - run_start_idx >= 3:
                runs.append((run_start_idx, idx))
            run_start_idx = None
    if run_start_idx is not None and len(all_bands) - run_start_idx >= 3:
        runs.append((run_start_idx, len(all_bands)))
    return runs


_RE_BULLET_PREFIX = re.compile(r"^(?:[・•▪▫■□●○◆◇▶▷]|[-‐–—]\s+|(?:\(?\d{1,2}[.)）]|[①-⑳]))")


def _is_bullet_column_lines(col_lines: Sequence["StructuredLine"]) -> bool:
    """箇条書きマーカー付きの中長文（平均12文字以上）が6割以上並ぶ段落列かを判定する。"""
    if len(col_lines) < 3:
        return False
    b_cnt = sum(1 for l in col_lines if _RE_BULLET_PREFIX.match((l.text or "").strip()))
    avg_len = sum(len((l.text or "").strip()) for l in col_lines) / len(col_lines)
    return (b_cnt / len(col_lines)) >= 0.6 and avg_len >= 12.0


def _is_pure_table_run(
    run_bands: Sequence[Tuple[float, List["StructuredLine"]]],
    med_h: float,
    y_tol: float,
) -> bool:
    """連続 Y 帯クラスタが並走散文を含まない純表（非散文・2列以上）か判定する。"""
    run_lines = [l for _, b in run_bands for l in b]
    if _analyze_column_side(run_lines, run_bands, med_h)["has_prose"]:
        return False
    rx1, _, rx2, _ = _bbox_of_lines(run_lines)
    run_nodes = [_node_from_line(l) for l in run_lines]
    proj = _compute_soft_x_projection(run_nodes, rx1, rx2, med_h, _PROJ_BIN_W)
    gaps = _extract_gap_runs(proj, rx1, _PROJ_BIN_W, min_gap_px=max(6.0, med_h * 0.35))
    if not gaps:
        return False
    split_xs = [g[0] for g in gaps]
    cols: List[List["StructuredLine"]] = [[] for _ in range(len(split_xs) + 1)]
    for l in run_lines:
        cx = l.x + l.width * 0.5
        col_i = 0
        while col_i < len(split_xs) and cx >= split_xs[col_i]:
            col_i += 1
        cols[col_i].append(l)
    non_empty_cols = [c for c in cols if len(c) >= 2]
    if len(non_empty_cols) < 2:
        return False
    # 箇条書き中長文が複数列に並ぶ 2 段組箇条書きは表として原子化しない
    if sum(1 for c in non_empty_cols if _is_bullet_column_lines(c)) >= 2:
        return False
    return not any(
        _analyze_column_side(c, _group_lines_by_y(c, y_tol), med_h)["has_prose"]
        for c in non_empty_cols
    )


def _apply_atomic_table_shielding(
    lines: List["StructuredLine"],
    is_vertical: bool,
    table_blocks: Optional[List["XmlLayoutBlock"]] = None,
) -> List[_LayoutNode]:
    """
    Stage 2: 表原子化保護。
    1. XML 明示 `<BLOCK TYPE="表組">` 内の複数列セル群を原子ノード化。
    2. 座標ベースの純表クラスタは「全列が非散文・3行以上・並走本文なし」に厳格限定し、
       左本文＋右表の混在レイアウト（test_composite_layout_*）を絶対に巻き込まない。
    """
    if not lines:
        return []
    if is_vertical:
        return [_node_from_line(l) for l in lines]

    med_h = _median_line_height(lines)
    y_tol = max(6.0, med_h * 0.45)

    if table_blocks:
        nodes, shielded_ids = _collect_xml_table_shield_nodes(lines, table_blocks, y_tol)
    else:
        nodes, shielded_ids = [], set()

    remaining = [l for l in lines if id(l) not in shielded_ids]
    if not remaining:
        return nodes

    all_bands = _group_lines_by_y(remaining, y_tol)
    for rs, re_idx in _find_pure_table_runs(all_bands):
        run_bands = all_bands[rs:re_idx]
        if _is_pure_table_run(run_bands, med_h, y_tol):
            run_lines = [l for _, b in run_bands for l in b]
            nodes.append(_atomic_node_from_lines(run_lines))
            for l in run_lines:
                shielded_ids.add(id(l))

    for l in remaining:
        if id(l) not in shielded_ids:
            nodes.append(_node_from_line(l))
    return nodes


# ---------------------------------------------------------------------------
# Stage 4 補助: 横書き垂直ガター検出・表内誤分割棄却スコア
# ---------------------------------------------------------------------------

def _is_table_internal_gutter(
    left_lines: Sequence["StructuredLine"],
    right_lines: Sequence["StructuredLine"],
    med_h: float,
    y_tol: float,
    rw: float,
    has_three_plus_band: bool,
) -> bool:
    """
    隣接する左右カラム候補の境界が「表の列間（引き裂くべきでない境界）」かを判定する。
    """
    left_bands = _group_lines_by_y(left_lines, y_tol)
    right_bands = _group_lines_by_y(right_lines, y_tol)
    left_info = _analyze_column_side(left_lines, left_bands, med_h)
    right_info = _analyze_column_side(right_lines, right_bands, med_h)

    paired_count = sum(
        1
        for l_cy, _ in left_bands
        if any(abs(r_cy - l_cy) <= y_tol for r_cy, _ in right_bands)
    )
    max_bands = max(len(left_bands), len(right_bands))
    paired_ratio = (paired_count / max_bands) if max_bands > 0 else 0.0

    # 1. 両側とも散文でない場合: 表の列同士と判定して分割棄却
    #    左右双方に句点「。」で終わる文、または箇条書きマーカー付きの中長文が揃い、ガターが広い場合は並列段組とみなす
    both_have_sentence_end = (
        any((l.text or "").strip().endswith("。") for l in left_lines)
        and any((l.text or "").strip().endswith("。") for l in right_lines)
    )
    left_max_x = max((l.x + l.width for l in left_lines), default=0.0)
    right_min_x = min((l.x for l in right_lines), default=0.0)
    actual_gap_x = right_min_x - left_max_x
    is_wide_card_pair = (
        (both_have_sentence_end and actual_gap_x >= max(med_h * 2.5, rw * 0.08))
        or (
            _is_bullet_column_lines(left_lines)
            and _is_bullet_column_lines(right_lines)
            and float(left_info["left_aligned_ratio"]) >= 0.8
            and float(right_info["left_aligned_ratio"]) >= 0.8
            and actual_gap_x >= max(med_h * 2.0, rw * 0.06)
        )
    )
    if not left_info["has_prose"] and not right_info["has_prose"] and not is_wide_card_pair:
        if has_three_plus_band:
            return True
        if paired_ratio >= 0.70:
            return True

    # 2. 片側に散文＋表1列目（複数列）が混在し、反対側が非散文セル列になる表内分割を棄却
    if has_three_plus_band:
        if float(left_info["multi_band_count"]) > 0 and not right_info["is_prose_col"]:
            return True
        if float(right_info["multi_band_count"]) > 0 and not left_info["is_prose_col"]:
            return True

    # 3. 2列キー・説明表の保護（左列が短い非散文項目名、右列と1対1行ペア、全行Y揃い・行間広め）
    if (
        not left_info["has_prose"]
        and float(left_info["avg_chars"]) < 10.0
        and len(left_bands) >= 3
        and len(left_lines) == len(left_bands)
        and len(right_lines) == len(right_bands)
        and paired_ratio >= 0.85
    ):
        left_w = max(l.x + l.width for l in left_lines) - min(l.x for l in left_lines)
        if rw > 0 and left_w < rw * 0.30:
            # 行間が文字高の 1.2 倍以上空いている表形式なら分割棄却
            y_gaps = [
                left_bands[i + 1][0] - left_bands[i][0] - med_h
                for i in range(len(left_bands) - 1)
            ]
            if y_gaps and float(np.median(y_gaps)) >= med_h * 1.1:
                return True

    return False


def _generate_micro_overlap_candidates(
    nodes: Sequence[_LayoutNode],
    rx1: float,
    rx2: float,
    med_h: float,
    existing_splits: Sequence[float],
) -> List[Tuple[float, float]]:
    """
    完全な空白ガターが見つからない（または表内ガターのみ）場合に、
    0〜数px の微小接触・微小重複を許容する垂直分割候補を生成する。
    """
    valid_nodes = [n for n in nodes if n.width > 0]
    if len(valid_nodes) < 4:
        return []

    rw = rx2 - rx1
    min_x = rx1 + rw * 0.12
    max_x = rx2 - rw * 0.12
    raw_xs: List[float] = []
    for n in valid_nodes:
        lc = n.x1 - 2.0
        rc = n.x2 + 2.0
        if min_x <= lc <= max_x:
            raw_xs.append(lc)
        if min_x <= rc <= max_x:
            raw_xs.append(rc)

    if not raw_xs:
        return []

    raw_xs.sort()
    dedup_xs: List[float] = []
    for x in raw_xs:
        if dedup_xs and abs(x - dedup_xs[-1]) < 2.0:
            continue
        if any(abs(x - ex) < 2.0 for ex in existing_splits):
            continue
        dedup_xs.append(x)

    cross_tol = max(10.0, rw * 0.015)
    total = len(valid_nodes)
    cands: List[Tuple[float, float]] = []
    for sx in dedup_xs:
        crossing = [
            n for n in valid_nodes if n.x1 < (sx - cross_tol) and n.x2 > (sx + cross_tol)
        ]
        if not crossing:
            cands.append((sx, 0.0))
        elif (
            len(crossing) == 1
            and (1.0 / total) < 0.10
            and crossing[0].width < rw * 0.50
        ):
            cands.append((sx, 0.0))

    return cands


def _validate_gutter_split_sequence(
    nodes: Sequence[_LayoutNode],
    split_xs: List[float],
    med_h: float,
    y_tol: float,
    rw: float,
    has_three_plus_band: bool,
) -> List[float]:
    """候補ガター列から、表内誤分割・行数不足のガターを棄却して確定ガター列を返す。"""
    if not split_xs:
        return []
    active_splits = sorted(split_xs)
    changed = True
    while changed and active_splits:
        changed = False
        buckets: List[List[_LayoutNode]] = [[] for _ in range(len(active_splits) + 1)]
        for n in nodes:
            idx = 0
            while idx < len(active_splits) and n.cx >= active_splits[idx]:
                idx += 1
            buckets[idx].append(n)

        for bi, b_nodes in enumerate(buckets):
            if sum(len(n.lines) for n in b_nodes) < 2:
                active_splits.pop(bi if bi < len(active_splits) else bi - 1)
                changed = True
                break
        if changed:
            continue

        for si in range(len(active_splits)):
            left_lines = _flatten_nodes_lines(buckets[si])
            right_lines = _flatten_nodes_lines(buckets[si + 1])
            if _is_table_internal_gutter(
                left_lines, right_lines, med_h, y_tol, rw, has_three_plus_band
            ):
                active_splits.pop(si)
                changed = True
                break

    return active_splits


def _select_best_fallback_gutter(
    nodes: Sequence[_LayoutNode],
    fb_cands: Sequence[Tuple[float, float]],
    rx1: float,
    rw: float,
    med_h: float,
    y_tol: float,
    has_three_plus_band: bool,
) -> Optional[float]:
    """微小接触フォールバック候補から最良の垂直分割座標をスコアリングして返す。"""
    best_sx: Optional[float] = None
    best_score = 0.0
    for sx, gw in fb_cands:
        left_lines = _flatten_nodes_lines([n for n in nodes if n.cx < sx])
        right_lines = _flatten_nodes_lines([n for n in nodes if n.cx >= sx])
        if len(left_lines) < 2 or len(right_lines) < 2:
            continue
        if _is_table_internal_gutter(
            left_lines, right_lines, med_h, y_tol, rw, has_three_plus_band
        ):
            continue

        l_info = _analyze_column_side(left_lines, _group_lines_by_y(left_lines, y_tol), med_h)
        r_info = _analyze_column_side(right_lines, _group_lines_by_y(right_lines, y_tol), med_h)

        score = 0.0
        if l_info["is_prose_col"] and float(l_info["left_aligned_ratio"]) >= 0.8:
            score += 100.0
        if r_info["is_prose_col"] and float(r_info["left_aligned_ratio"]) >= 0.8:
            score += 100.0
        if l_info["is_single_col"]:
            score += 30.0
        if r_info["is_single_col"]:
            score += 30.0
        score += 40.0 * float(l_info["left_aligned_ratio"])
        score += 40.0 * float(r_info["left_aligned_ratio"])
        score += min(max(gw, 0.0), 60.0) * 0.2
        score -= abs((sx - rx1) / rw - 0.5) * 10.0

        if score > best_score:
            best_score = score
            best_sx = sx
    return best_sx


def _find_valid_vertical_gutters(
    nodes: Sequence[_LayoutNode],
    rx1: float,
    rx2: float,
    med_h: float,
    allow_fallback: bool = True,
) -> List[float]:
    """
    横書き領域内の有効な垂直ガター群 g_1 < g_2 < ... < g_{k-1} を全数同時検出する。
    - 最小ガター幅: max(6px, med_h * 0.35)
    - 各カラム最低 2 行（原子化表ノードは内部行数でカウント）
    - 表内誤分割の隣接カラムを自動マージ（棄却）
    """
    all_lines = _flatten_nodes_lines(nodes)
    rw = rx2 - rx1
    if len(all_lines) < 4 or rw <= 0:
        return []

    y_tol = max(6.0, med_h * 0.45)
    has_three_plus_band = any(len(band) >= 3 for _, band in _group_lines_by_y(all_lines, y_tol))
    min_gutter_w = max(4.0, min(med_h * 0.30, rw * 0.010))
    proj = _compute_soft_x_projection(nodes, rx1, rx2, med_h, _PROJ_BIN_W)
    raw_gaps = _extract_gap_runs(proj, rx1, _PROJ_BIN_W, min_gap_px=min_gutter_w, max_density=0)

    # 端すぎるガター（領域幅の 8% 未満の端寄せゴミ）は除外
    edge_margin = rw * 0.08
    filtered_mids = [mid for mid, _ in raw_gaps if (rx1 + edge_margin) <= mid <= (rx2 - edge_margin)]
    valid_splits = _validate_gutter_split_sequence(
        nodes, filtered_mids, med_h, y_tol, rw, has_three_plus_band
    )

    if not valid_splits and allow_fallback:
        fb_cands = _generate_micro_overlap_candidates(nodes, rx1, rx2, med_h, filtered_mids)
        best_sx = _select_best_fallback_gutter(
            nodes, fb_cands, rx1, rw, med_h, y_tol, has_three_plus_band
        )
        if best_sx is not None:
            return [best_sx]
    return valid_splits


# ---------------------------------------------------------------------------
# Stage 3: 動的 Pre-Mask 抽出（跨ぎ要素・継続行の退避）
# ---------------------------------------------------------------------------

def _has_opposite_node_at_same_y(
    target_idx: int, nodes: Sequence[_LayoutNode], y_tol: float
) -> bool:
    """同一 Y 帯に水平方向で重ならない別ノード（対向カラム行等）が存在するか判定する。"""
    t = nodes[target_idx]
    for j, o in enumerate(nodes):
        if j == target_idx:
            continue
        if abs(o.cy - t.cy) <= y_tol:
            if o.x2 <= t.x1 + 4.0 or o.x1 >= t.x2 - 4.0:
                return True
    return False


def _find_provisional_gutters_for_pre_mask(
    nodes: List[_LayoutNode],
    rx1: float,
    rx2: float,
    med_h: float,
    rw: float,
    y_tol: float,
) -> List[float]:
    """幅広ノードの仮除外と局所谷探索により、Pre-Mask 判定用の仮垂直ガター群を返す。"""
    seed_wide_indices: Set[int] = set()
    for idx, n in enumerate(nodes):
        if n.is_atomic_table:
            continue
        is_wide = n.width >= rw * 0.55
        is_centered_heading = (
            len(n.lines) == 1
            and (n.lines[0].heading_level > 0 or "タイトル" in n.lines[0].line_type)
            and n.width >= rw * 0.35
            and abs(n.cx - (rx1 + rw * 0.5)) <= rw * 0.12
        )
        if (is_wide or is_centered_heading) and not _has_opposite_node_at_same_y(idx, nodes, y_tol):
            seed_wide_indices.add(idx)

    non_wide_nodes = [n for i, n in enumerate(nodes) if i not in seed_wide_indices]
    prov_gutters = _find_valid_vertical_gutters(non_wide_nodes, rx1, rx2, med_h, allow_fallback=True)
    if prov_gutters:
        return prov_gutters

    # 非幅広ノード群でもガターが見つからない場合、局所谷で交差跨ぎを検出する
    proj = _compute_soft_x_projection(nodes, rx1, rx2, med_h, _PROJ_BIN_W)
    max_cross = max(1, min(2, int(len(nodes) * 0.10)))
    edge_margin = rw * 0.08
    min_gutter_w = max(4.0, min(med_h * 0.30, rw * 0.010))
    valley_gaps = [
        mid
        for mid, _ in _extract_gap_runs(proj, rx1, _PROJ_BIN_W, min_gap_px=min_gutter_w, max_density=max_cross)
        if (rx1 + edge_margin) <= mid <= (rx2 - edge_margin)
    ]
    if not valley_gaps:
        return []

    cross_tol = max(6.0, med_h * 0.40)
    crossing_ids = {
        idx
        for idx, n in enumerate(nodes)
        if not n.is_atomic_table and any(n.x1 < (g - cross_tol) and n.x2 > (g + cross_tol) for g in valley_gaps)
    }
    if crossing_ids and len(crossing_ids) < len(nodes) * 0.40:
        rem = [n for i, n in enumerate(nodes) if i not in crossing_ids]
        return _find_valid_vertical_gutters(rem, rx1, rx2, med_h, allow_fallback=False)
    return []


def _rescue_pre_mask_continuations(
    ordered_nodes: List[_LayoutNode],
    pre_mask_flags: List[bool],
    strict_tb_ids: Set[int],
    rw: float,
    med_h: float,
    y_tol: float,
) -> None:
    """同一 textblock 継続行・リード文最終行・前後挟まれ行を Pre-Mask へ救済する。"""
    for pos, n in enumerate(ordered_nodes):
        if pre_mask_flags[pos] or n.is_atomic_table or len(n.lines) != 1:
            continue
        tb_id = n.lines[0].textblock_id
        if tb_id >= 0 and tb_id in strict_tb_ids and not _has_opposite_node_at_same_y(pos, ordered_nodes, y_tol):
            pre_mask_flags[pos] = True

    for pos, n in enumerate(ordered_nodes):
        if pre_mask_flags[pos] or pos == 0 or n.is_atomic_table or not pre_mask_flags[pos - 1]:
            continue
        if _has_opposite_node_at_same_y(pos, ordered_nodes, y_tol):
            continue
        prev_n = ordered_nodes[pos - 1]
        gap_prev = n.y1 - prev_n.y2
        line_h = max(n.height, prev_n.height, med_h)
        if gap_prev <= line_h * 1.6 and (prev_n.x1 - rw * 0.03) <= n.x1 <= (prev_n.x1 + rw * 0.08):
            next_is_pm = pos + 1 < len(ordered_nodes) and pre_mask_flags[pos + 1]
            txt = n.lines[-1].text.rstrip() if n.lines else ""
            ends_sentence = txt.endswith(("。", "．", "！", "？", ".", "!", "?", "」", "）", ")"))
            gap_next = ordered_nodes[pos + 1].y1 - n.y2 if pos + 1 < len(ordered_nodes) else line_h * 3.0
            if next_is_pm or ends_sentence or gap_next > max(gap_prev * 1.25, line_h * 0.8):
                pre_mask_flags[pos] = True

    for pos in range(1, len(ordered_nodes) - 1):
        if not pre_mask_flags[pos] and pre_mask_flags[pos - 1] and pre_mask_flags[pos + 1]:
            if not ordered_nodes[pos].is_atomic_table and not _has_opposite_node_at_same_y(pos, ordered_nodes, y_tol):
                pre_mask_flags[pos] = True


def _extract_pre_mask_nodes(
    nodes: List[_LayoutNode],
    rx1: float,
    rx2: float,
    med_h: float,
) -> Tuple[List[_LayoutNode], List[_LayoutNode]]:
    """
    Stage 3: 領域内の跨ぎ要素（段抜き見出し・全幅リード文＋継続行）を Pre-Mask 退避する。
    20%/80% サイドバーの 80% 本文や、左本文＋右表の片側見出し (SHAFT 等) を誤退避しないよう、
    「仮検出ガターを実際に跨ぐか」「同一 Y 帯に対向要素がないか」で厳格判定する。

    戻り値: (pre_mask_nodes, body_nodes)
    """
    if len(nodes) < 4:
        return [], list(nodes)

    rw = rx2 - rx1
    if rw <= 0:
        return [], list(nodes)

    y_tol = max(6.0, med_h * 0.45)
    prov_gutters = _find_provisional_gutters_for_pre_mask(nodes, rx1, rx2, med_h, rw, y_tol)
    if not prov_gutters:
        return [], list(nodes)

    cross_tol = max(6.0, med_h * 0.40)
    pre_mask_flags = [False] * len(nodes)
    order_idx = sorted(range(len(nodes)), key=lambda i: (nodes[i].y1, nodes[i].x1))
    ordered_nodes = [nodes[i] for i in order_idx]

    strict_tb_ids: Set[int] = set()
    for pos, n in enumerate(ordered_nodes):
        if n.is_atomic_table:
            continue
        if any(n.x1 < (g - cross_tol) and n.x2 > (g + cross_tol) for g in prov_gutters):
            pre_mask_flags[pos] = True
            if len(n.lines) == 1 and n.lines[0].textblock_id >= 0:
                strict_tb_ids.add(n.lines[0].textblock_id)

    _rescue_pre_mask_continuations(ordered_nodes, pre_mask_flags, strict_tb_ids, rw, med_h, y_tol)

    pre_mask_nodes = [n for n, f in zip(ordered_nodes, pre_mask_flags) if f]
    body_nodes = [n for n, f in zip(ordered_nodes, pre_mask_flags) if not f]
    return pre_mask_nodes, body_nodes


# ---------------------------------------------------------------------------
# Stage 4 & 5: 横書き適応的再帰 XY-Cut + Pre-Mask 幾何的再挿入
# ---------------------------------------------------------------------------

def _expand_leaf_nodes_horizontal(
    nodes: Sequence[_LayoutNode],
) -> List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]:
    """葉ノード群を横書き読み順へ展開し、単一カラムグループとして返す。"""
    lines = _sort_lines_horizontal(_flatten_nodes_lines(nodes))
    if not lines:
        return []
    return [(_bbox_of_lines(lines), lines)]


def _estimate_horizontal_line_step(nodes: Sequence[_LayoutNode], med_h: float) -> float:
    """領域内の標準行送りピッチ (dy) を推定する。"""
    ys = sorted(n.cy for n in nodes)
    diffs = [ys[i + 1] - ys[i] for i in range(len(ys) - 1) if (ys[i + 1] - ys[i]) > med_h * 0.4]
    return float(np.median(diffs)) if diffs else med_h * 1.6


def _find_y_cut_priority_split(
    nodes: Sequence[_LayoutNode],
    rx1: float,
    ry1: float,
    rx2: float,
    ry2: float,
    med_h: float,
) -> Optional[float]:
    """
    Stage 4(a): 領域全体を横断する水平ギャップを探索し、上下で段組構造が異なる場合
    （例: 上2段＋下3段入れ子、全幅見出し＋下多段）に Y カット優先の分割 Y 座標を返す。
    """
    rw = rx2 - rx1
    proj_y = _compute_soft_y_projection(nodes, ry1, ry2, med_h, _PROJ_BIN_W)
    line_step = _estimate_horizontal_line_step(nodes, med_h)
    normal_blank = max(0.0, line_step - med_h)

    # まず全幅に有効な垂直ガターがあるか確認（上下検証と同じ条件で対称比較する）
    whole_gutters = _find_valid_vertical_gutters(nodes, rx1, rx2, med_h, allow_fallback=True)

    if not whole_gutters:
        # 全体で共通の垂直ガターがない場合: 通常の段落/セクション間ギャップでも上下で多段になれば Y カット
        scan_min_gap_y = max(med_h * 0.75, 10.0)
        strict_min_gap_y = scan_min_gap_y
    else:
        # 全体に共通の垂直ガターがある場合:
        # - 通常の段数/ガター変化は大きなギャップ (strict_min_gap_y) を要求
        # - 片側が1〜2行の中央/横断見出し行である場合のみ中規模ギャップ (scan_min_gap_y) でも分離
        strict_min_gap_y = max(normal_blank * 2.0, med_h * 1.8, 32.0)
        scan_min_gap_y = max(med_h * 1.2, 14.0)

    y_gaps = _extract_gap_runs(proj_y, ry1, _PROJ_BIN_W, min_gap_px=scan_min_gap_y, max_density=0)
    if not y_gaps:
        return None

    # 最も広いギャップから順に検証
    for gap_y, gap_h in sorted(y_gaps, key=lambda g: -g[1]):
        upper = [n for n in nodes if n.cy < gap_y]
        lower = [n for n in nodes if n.cy >= gap_y]
        if not upper or not lower:
            continue

        u_gutters = _find_valid_vertical_gutters(upper, rx1, rx2, med_h, allow_fallback=True)
        l_gutters = _find_valid_vertical_gutters(lower, rx1, rx2, med_h, allow_fallback=True)

        if not whole_gutters:
            # 全体で切れなかったが、上または下が多段組として切れるなら Y カット採用
            if u_gutters or l_gutters:
                return gap_y
        else:
            # 全体に共通ガターがある場合は、上下双方で多段構造が成立し、
            # かつ段数またはガター位置が実際に変化するときのみ Y カットを優先する
            # （片側が1〜3行しかなくガター未検出になっただけのケースを誤分割しない）
            if u_gutters and l_gutters and gap_h >= strict_min_gap_y:
                if len(u_gutters) != len(l_gutters):
                    return gap_y
                if any(abs(ug - lg) > rw * 0.08 for ug, lg in zip(u_gutters, l_gutters)):
                    return gap_y
            # 片側が多段組、もう片側が少数の横断・中央見出し行（1〜2行）の場合は
            # 見出し行が中央カラムへ吸い込まれないよう Y カットを優先する
            # （左カラムや右カラムの最終1行を誤検出しないよう、中心座標が領域中央付近にあること）
            elif u_gutters and len(lower) <= 2 and all(
                n.width >= rw * 0.15 and abs(n.cx - (rx1 + rw * 0.5)) <= rw * 0.12
                for n in lower
            ):
                return gap_y
            elif l_gutters and len(upper) <= 2 and all(
                n.width >= rw * 0.15 and abs(n.cx - (rx1 + rw * 0.5)) <= rw * 0.12
                for n in upper
            ):
                return gap_y

    # 全体で切れず、1回の Y カットだけでは上下双方に全幅要素（段抜き見出し＋下部全幅表等）が残る場合:
    # 全幅横断要素を上下へ分離でき、かつ片側の非全幅ノード群に有効な垂直ガターが存在すれば Y カットを採用
    if not whole_gutters:
        wide_thresh = rw * 0.55
        for gap_y, _gap_h in sorted(y_gaps, key=lambda g: -g[1]):
            upper = [n for n in nodes if n.cy < gap_y]
            lower = [n for n in nodes if n.cy >= gap_y]
            if not upper or not lower:
                continue
            u_has_wide = any(n.width >= wide_thresh for n in upper)
            l_has_wide = any(n.width >= wide_thresh for n in lower)
            if not (u_has_wide and l_has_wide):
                continue
            u_narrow = [n for n in upper if n.width < wide_thresh]
            l_narrow = [n for n in lower if n.width < wide_thresh]
            if (
                len(u_narrow) >= 4
                and _find_valid_vertical_gutters(u_narrow, rx1, rx2, med_h, allow_fallback=True)
            ) or (
                len(l_narrow) >= 4
                and _find_valid_vertical_gutters(l_narrow, rx1, rx2, med_h, allow_fallback=True)
            ):
                return gap_y

    return None


_RE_PM_FOOTNOTE_PREFIX = re.compile(
    r"^(?:※|＊|注(?:\s*[0-9０-９]+|[:：・\s)）]|$)|註|[（(]?\s*(?:出典|出所|参考|資料))"
)


def _classify_pre_mask_semantic_role(pm: _LayoutNode) -> str:
    """
    XY-Cut++ の Cross-Modal Matching に基づき、Pre-Mask 退避要素の軽量セマンティック役割を分類する。
    - "heading": 見出し・タイトル（直下のブロック群の先頭へ強く紐付け）
    - "footnote": 出典・注記（直上のブロック群の末尾へ強く紐付け）
    - "body": それ以外のリード文・横断本文（最近傍の帯へ紐付け）
    """
    if not pm.lines:
        return "body"
    first_txt = (pm.lines[0].text or "").strip()
    if _RE_PM_FOOTNOTE_PREFIX.match(first_txt):
        return "footnote"
    if any(
        (l.heading_level > 0 or "タイトル" in (l.line_type or "") or "見出し" in (l.line_type or ""))
        for l in pm.lines
    ):
        return "heading"
    if len(pm.lines) == 1 and len(first_txt) <= 32 and not first_txt.endswith("。"):
        return "heading"
    return "body"


def _select_nearest_band_indices(
    candidate_indices: Sequence[int],
    sub_groups: Sequence[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]],
    *,
    is_below: bool,
    med_h: float,
) -> List[int]:
    """
    上下いずれかの候補グループ群から、pm に最も近い Y 帯に属するグループ群だけを抽出する。
    （上段と下段が別セクションの場合に、遠い段へ誤って跨いで紐付くのを防ぐ）
    """
    if not candidate_indices:
        return []
    band_tol = max(med_h * 2.5, 36.0)
    if is_below:
        anchor_y = min(sub_groups[gi][0][1] for gi in candidate_indices)
        return [gi for gi in candidate_indices if sub_groups[gi][0][1] <= anchor_y + band_tol]
    anchor_y = max(sub_groups[gi][0][3] for gi in candidate_indices)
    return [gi for gi in candidate_indices if sub_groups[gi][0][3] >= anchor_y - band_tol]


def _reinsert_pre_mask_nodes(
    sub_groups: List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]],
    pre_mask_nodes: List[_LayoutNode],
    med_h: float,
) -> List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]:
    """
    Stage 5 (XY-Cut++ Cross-Modal Matching):
    Pre-Mask 退避した跨ぎ要素を、水平重複・垂直近接帯・セマンティック役割
    （見出しは直下帯の直前、出典/注記は直上帯の直後）を組み合わせて再挿入する。
    """
    if not pre_mask_nodes:
        return sub_groups
    if not sub_groups:
        return _expand_leaf_nodes_horizontal(pre_mask_nodes)

    before_slots: List[List[_LayoutNode]] = [[] for _ in range(len(sub_groups))]
    after_slots: List[List[_LayoutNode]] = [[] for _ in range(len(sub_groups))]

    sorted_pm = sorted(pre_mask_nodes, key=lambda n: (n.y1, n.x1))
    for pm in sorted_pm:
        overlapped: List[int] = []
        for gi, (gb, _) in enumerate(sub_groups):
            gx1, _gy1, gx2, _gy2 = gb
            ov = min(pm.x2, gx2) - max(pm.x1, gx1)
            min_w = min(pm.width, max(1.0, gx2 - gx1))
            if ov > min_w * 0.15:
                overlapped.append(gi)

        if not overlapped:
            nearest = min(
                range(len(sub_groups)),
                key=lambda gi: abs(pm.cy - (sub_groups[gi][0][1] + sub_groups[gi][0][3]) * 0.5)
                + abs(pm.cx - (sub_groups[gi][0][0] + sub_groups[gi][0][2]) * 0.5) * 0.5,
            )
            overlapped = [nearest]

        role = _classify_pre_mask_semantic_role(pm)
        # 水平重複グループを pm より下（直下候補）と上（直上候補）へ分離
        below_cands = [gi for gi in overlapped if sub_groups[gi][0][1] >= pm.cy - med_h * 0.5]
        above_cands = [gi for gi in overlapped if sub_groups[gi][0][3] <= pm.cy + med_h * 0.5]

        below_band = _select_nearest_band_indices(below_cands, sub_groups, is_below=True, med_h=med_h)
        above_band = _select_nearest_band_indices(above_cands, sub_groups, is_below=False, med_h=med_h)

        if role == "heading" and below_band:
            before_slots[min(below_band)].append(pm)
        elif role == "footnote" and above_band:
            after_slots[max(above_band)].append(pm)
        elif below_band and not above_band:
            before_slots[min(below_band)].append(pm)
        elif above_band and not below_band:
            after_slots[max(above_band)].append(pm)
        elif below_band and above_band:
            dist_below = min(sub_groups[gi][0][1] for gi in below_band) - pm.y2
            dist_above = pm.y1 - max(sub_groups[gi][0][3] for gi in above_band)
            if dist_below <= dist_above:
                before_slots[min(below_band)].append(pm)
            else:
                after_slots[max(above_band)].append(pm)
        else:
            # 完全に同一 Y 帯内へ重なっている場合のフォールバック
            first_i = min(overlapped)
            last_i = max(overlapped)
            min_g_y1 = min(sub_groups[gi][0][1] for gi in overlapped)
            max_g_y2 = max(sub_groups[gi][0][3] for gi in overlapped)
            if abs(pm.cy - min_g_y1) <= abs(pm.cy - max_g_y2):
                before_slots[first_i].append(pm)
            else:
                after_slots[last_i].append(pm)

    merged: List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]] = []
    for gi, grp in enumerate(sub_groups):
        if before_slots[gi]:
            pm_lines = _sort_lines_horizontal(_flatten_nodes_lines(before_slots[gi]))
            merged.append((_bbox_of_lines(pm_lines), pm_lines))
        merged.append(grp)
        if after_slots[gi]:
            pm_lines = _sort_lines_horizontal(_flatten_nodes_lines(after_slots[gi]))
            merged.append((_bbox_of_lines(pm_lines), pm_lines))

    return merged


def _recursive_xy_cut_horizontal(
    nodes: List[_LayoutNode],
    region_bbox: Tuple[float, float, float, float],
    depth: int = 0,
) -> List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]:
    """横書き領域に対する H-XYCut++ 適応的再帰分割（Stage 3〜5）。"""
    if not nodes:
        return []
    if len(nodes) <= 1 or depth >= _MAX_RECURSION_DEPTH:
        return _expand_leaf_nodes_horizontal(nodes)

    all_lines = _flatten_nodes_lines(nodes)
    med_h = _median_line_height(all_lines)
    rx1, ry1, rx2, ry2 = region_bbox

    # Stage 4(a): 大水平ギャップによる Y カット優先チェック（上2段＋下3段入れ子等）
    y_cut = _find_y_cut_priority_split(nodes, rx1, ry1, rx2, ry2, med_h)
    if y_cut is not None:
        upper = [n for n in nodes if n.cy < y_cut]
        lower = [n for n in nodes if n.cy >= y_cut]
        if upper and lower:
            res: List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]] = []
            res.extend(_recursive_xy_cut_horizontal(upper, (rx1, ry1, rx2, y_cut), depth + 1))
            res.extend(_recursive_xy_cut_horizontal(lower, (rx1, y_cut, rx2, ry2), depth + 1))
            return res

    # Stage 4(b): まず Pre-Mask なしで直接切れる有効な垂直ガターを確認
    # （20%/80% サイドバーや左2段抜き見出し＋3段組の第2ガター等）
    direct_gutters = _find_valid_vertical_gutters(nodes, rx1, rx2, med_h, allow_fallback=False)
    if direct_gutters:
        return _split_horizontal_by_gutters(nodes, direct_gutters, region_bbox, depth)

    # Stage 3: 動的 Pre-Mask 抽出（跨ぎ要素を退避）
    pre_mask_nodes, body_nodes = _extract_pre_mask_nodes(nodes, rx1, rx2, med_h)
    if pre_mask_nodes and body_nodes:
        # ページ中段を全幅または中央横断する Pre-Mask 要素（上下両方に本文がある）は Y パーティションで分割
        rw = rx2 - rx1
        mid_splitters = [
            pm
            for pm in pre_mask_nodes
            if (
                pm.width >= rw * 0.55
                or (
                    pm.width >= rw * 0.30
                    and abs(pm.cx - (rx1 + rw * 0.5)) <= rw * 0.15
                )
            )
            and any(b.y2 <= pm.y1 + med_h * 0.3 for b in body_nodes)
            and any(b.y1 >= pm.y2 - med_h * 0.3 for b in body_nodes)
        ]
        if mid_splitters:
            pivot = min(mid_splitters, key=lambda n: n.y1)
            above = [n for n in nodes if n is not pivot and n.cy < pivot.y1]
            same_band = [
                n
                for n in nodes
                if n is pivot or (pivot.y1 <= n.cy <= pivot.y2)
            ]
            below = [n for n in nodes if n not in same_band and n.cy > pivot.y2]
            if above and below:
                res = []
                res.extend(
                    _recursive_xy_cut_horizontal(above, (rx1, ry1, rx2, pivot.y1), depth + 1)
                )
                res.extend(_expand_leaf_nodes_horizontal(same_band))
                res.extend(
                    _recursive_xy_cut_horizontal(below, (rx1, pivot.y2, rx2, ry2), depth + 1)
                )
                return res

        # 退避後の本文群に再帰 XY-Cut を適用し、Stage 5 で Pre-Mask を幾何的再挿入
        body_bbox = _bbox_of_nodes(body_nodes)
        sub_groups = _recursive_xy_cut_horizontal(
            body_nodes, (rx1, body_bbox[1], rx2, body_bbox[3]), depth + 1
        )
        return _reinsert_pre_mask_nodes(sub_groups, pre_mask_nodes, med_h)

    # 微小接触フォールバック付き垂直ガター探索（左本文と右表の 0/-2/-4px 接触対応）
    fallback_gutters = _find_valid_vertical_gutters(nodes, rx1, rx2, med_h, allow_fallback=True)
    if fallback_gutters:
        return _split_horizontal_by_gutters(nodes, fallback_gutters, region_bbox, depth)

    # 分割不可 → 葉ノード
    return _expand_leaf_nodes_horizontal(nodes)


def _split_horizontal_by_gutters(
    nodes: Sequence[_LayoutNode],
    gutters: List[float],
    region_bbox: Tuple[float, float, float, float],
    depth: int,
) -> List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]:
    """垂直ガター列 g_1 < ... < g_{k-1} で領域を K 分割し、左→右へ再帰処理する。"""
    rx1, ry1, rx2, ry2 = region_bbox
    edges = [rx1] + sorted(gutters) + [rx2]
    buckets: List[List[_LayoutNode]] = [[] for _ in range(len(gutters) + 1)]
    for n in nodes:
        col_i = 0
        while col_i < len(gutters) and n.cx >= gutters[col_i]:
            col_i += 1
        buckets[col_i].append(n)

    result: List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]] = []
    for col_i, b_nodes in enumerate(buckets):
        if not b_nodes:
            continue
        sub_bbox = (edges[col_i], ry1, edges[col_i + 1], ry2)
        result.extend(_recursive_xy_cut_horizontal(b_nodes, sub_bbox, depth + 1))
    return result


# ---------------------------------------------------------------------------
# Stage 4 (縦書き): 水平ガター検出（上下 2〜3 段組）+ 単段 ORDER 不変保護
# ---------------------------------------------------------------------------

def _is_monotonic_vertical_order(
    lines: Sequence["StructuredLine"], page_w: int, med_char_w: float
) -> bool:
    """
    縦書き単段の入力行リストがすでに概ね右→左の単調な読み順 (ORDER) になっているか判定する。
    単調であれば現行の ORDER 順を不変に保つために使用する。
    """
    if len(lines) <= 2:
        return True

    # 連続する行間で X が大きく右へ戻る（逆行する）割合をチェック
    backward_jumps = 0
    severe_jump = False
    tol = max(med_char_w * 0.85, 16.0)
    severe_tol = max(page_w * 0.25, med_char_w * 4.0)

    for i in range(len(lines) - 1):
        cx_curr = lines[i].x + lines[i].width * 0.5
        cx_next = lines[i + 1].x + lines[i + 1].width * 0.5
        dx = cx_next - cx_curr  # 縦書きは右→左なので通常 dx <= 0
        if dx > tol:
            backward_jumps += 1
            if dx > severe_tol:
                severe_jump = True

    if severe_jump and backward_jumps >= 2:
        return False
    return (backward_jumps / max(1, len(lines) - 1)) <= 0.20


def _group_lines_by_y_splits(
    lines: Sequence["StructuredLine"], y_splits: Sequence[float]
) -> List[List["StructuredLine"]]:
    """行中心 Y 座標を用いて、水平ガター分割位置ごとの帯バケットへ振り分ける。"""
    bands: List[List["StructuredLine"]] = [[] for _ in range(len(y_splits) + 1)]
    for l in lines:
        cy = l.y + l.height * 0.5
        bi = 0
        while bi < len(y_splits) and cy >= y_splits[bi]:
            bi += 1
        bands[bi].append(l)
    return bands


def _is_horizontal_band(lines: Sequence["StructuredLine"]) -> bool:
    """縦書きページ内に混在する横書き帯（下部のお問合せフッター等）か判定する。"""
    return bool(lines) and all(l.width > max(l.height * 2.0, 1.0) for l in lines)


def _find_vertical_spanning_title_lines(
    lines: Sequence["StructuredLine"], med_char_w: float
) -> List["StructuredLine"]:
    """
    段間水平ガターを縦に貫通して本文の分割を妨げる大見出し群（右端に並ぶ太い縦書きタイトル 1〜4 行）を抽出する。
    """
    if len(lines) < 6:
        return []
    max_x2 = max(l.x + l.width for l in lines)
    region_span_x = max(1.0, max_x2 - min(l.x for l in lines))
    thick_thresh = max(med_char_w * 1.5, 11.0)

    # まず右端から左へスキャンし、本文より明確に太い縦書きタイトル行が連続する領域（右端 35% 圏内）を集める
    vert_lines = [l for l in lines if l.height > max(l.width * 2.0, 1.0)]
    if not vert_lines:
        return []
    vert_lines.sort(key=lambda l: -(l.x + l.width * 0.5))

    candidates: List["StructuredLine"] = []
    for l in vert_lines:
        is_thick = l.width >= thick_thresh
        is_in_right_band = (max_x2 - l.x) <= max(med_char_w * 16.0, region_span_x * 0.35)
        if is_thick and is_in_right_band:
            candidates.append(l)
            if len(candidates) >= 4:
                break
        elif candidates:
            # タイトル群の左側に通常本文行が現れたら探索終了
            break
        else:
            # 最右端が太字タイトルでない場合でも、ごく狭いノイズ行1本までは許容しない
            break

    if 1 <= len(candidates) <= 4:
        # 候補群の左端より右に通常本文行が混在していないか確認（誤って本文を巻き込まない）
        min_title_x = min(l.x for l in candidates)
        cand_ids = {id(l) for l in candidates}
        has_body_to_right = any(
            id(l) not in cand_ids
            and l.height > max(l.width * 2.0, 1.0)
            and (l.x + l.width * 0.5) >= min_title_x
            for l in lines
        )
        if not has_body_to_right:
            return candidates
    return []


def _validate_vertical_y_splits(
    lines: Sequence["StructuredLine"],
    cand_splits: Sequence[float],
    x_tol: float,
) -> List[float]:
    """各帯の行数・縦行本数および上下帯の X 範囲重なりを満たす水平ガターのみ残す。"""
    active = sorted(cand_splits)
    changed = True
    while changed and active:
        changed = False
        bands = _group_lines_by_y_splits(lines, active)
        for bi, b_lines in enumerate(bands):
            if _is_horizontal_band(b_lines):
                continue
            if len(b_lines) < 2 or len(_group_lines_by_x_desc(b_lines, x_tol)) < 2:
                active.pop(bi if bi < len(active) else bi - 1)
                changed = True
                break
        if changed:
            continue

        # 隣接する上下帯の X 範囲重なりを確認（対角配置の誤分割防止）
        for si in range(len(active)):
            ub = _bbox_of_lines(bands[si])
            lb = _bbox_of_lines(bands[si + 1])
            x_ov = min(ub[2], lb[2]) - max(ub[0], lb[0])
            min_w = min(max(1.0, ub[2] - ub[0]), max(1.0, lb[2] - lb[0]))
            if x_ov < min_w * 0.25:
                active.pop(si)
                changed = True
                break
    return active


def _try_split_band_with_spanning_title(
    b_lines: Sequence["StructuredLine"],
    med_char_w: float,
    x_tol: float,
    min_gap_y: float,
) -> Optional[List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]]:
    """
    単一縦書き帯の中で、右端の大見出し（縦貫タイトル行）が内部の水平ガターを塞いでいる場合に
    タイトル行を先頭へ分離し、残りの本文帯を上段→下段（段内は右→左）へ分割する。
    """
    title_lines = _find_vertical_spanning_title_lines(b_lines, med_char_w)
    if not title_lines:
        return None
    title_ids = {id(l) for l in title_lines}
    body_lines = [l for l in b_lines if id(l) not in title_ids]
    if len(body_lines) < 4:
        return None
    by1 = min(float(l.y) for l in body_lines)
    by2 = max(float(l.y + l.height) for l in body_lines)
    body_nodes = [_node_from_line(l) for l in body_lines]
    body_proj_y = _compute_soft_y_projection(body_nodes, by1, by2, med_char_w, _PROJ_BIN_W)
    body_raw_gaps = _extract_gap_runs(body_proj_y, by1, _PROJ_BIN_W, min_gap_px=min_gap_y, max_density=0)
    body_splits = (
        _validate_vertical_y_splits(body_lines, [mid for mid, _ in body_raw_gaps], x_tol)
        if body_raw_gaps
        else []
    )
    if not body_splits:
        return None
    non_h_bands = [
        b for b in _group_lines_by_y_splits(body_lines, body_splits) if not _is_horizontal_band(b)
    ]
    if len(non_h_bands) < 2:
        return None
    ordered_titles = _sort_lines_vertical(title_lines, med_char_w)
    sub_groups: List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]] = [
        (_bbox_of_lines(ordered_titles), ordered_titles)
    ]
    for sub in _group_lines_by_y_splits(body_lines, body_splits):
        if not sub:
            continue
        if _is_horizontal_band(sub):
            ordered_sub = sorted(sub, key=lambda l: (l.y, l.x))
        else:
            ordered_sub = _sort_lines_vertical(sub, med_char_w)
        sub_groups.append((_bbox_of_lines(ordered_sub), ordered_sub))
    return sub_groups


def _build_vertical_band_groups(
    lines: Sequence["StructuredLine"],
    y_splits: Sequence[float],
    med_char_w: float,
    x_tol: float,
    min_gap_y: float,
) -> List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]:
    """水平ガター分割位置ごとの帯を、横書き帯は上→下・縦書き帯は右→左で並べて返す。"""
    groups: List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]] = []
    for b_lines in _group_lines_by_y_splits(lines, y_splits):
        if not b_lines:
            continue
        if _is_horizontal_band(b_lines):
            ordered_band = sorted(b_lines, key=lambda l: (l.y, l.x))
            groups.append((_bbox_of_lines(ordered_band), ordered_band))
            continue
        title_split = _try_split_band_with_spanning_title(b_lines, med_char_w, x_tol, min_gap_y)
        if title_split is not None:
            groups.extend(title_split)
            continue
        ordered_band = _sort_lines_vertical(b_lines, med_char_w)
        groups.append((_bbox_of_lines(ordered_band), ordered_band))
    return groups


def _reorder_vertical_region(
    lines: List["StructuredLine"],
    region_bbox: Tuple[float, float, float, float],
    page_w: int,
) -> List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]:
    """
    縦書き領域の読み順復元:
    1. 水平ガター（gap_y >= max(med_char_w * 1.5, 10px)）で上下 2〜3 段組を検出し、
       上段 → 下段（Y 昇順）、段内は右 → 左（X 中心降順）に並べる。
    2. 縦貫タイトル行がガターを塞いでいる場合は一時分離して本文の段分割を優先する。
    3. 単段かつ入力 ORDER が単調な場合は現行結果を完全に不変維持する。
    """
    if not lines:
        return []
    if len(lines) <= 1:
        return [(_bbox_of_lines(lines), list(lines))]

    med_char_w = _median_char_width(lines)
    x_tol = max(6.0, med_char_w * 0.45)
    nodes = [_node_from_line(l) for l in lines]
    _rx1, ry1, _rx2, ry2 = region_bbox

    min_gap_y = max(med_char_w * 1.5, 10.0)
    proj_y = _compute_soft_y_projection(nodes, ry1, ry2, med_char_w, _PROJ_BIN_W)
    raw_y_gaps = _extract_gap_runs(proj_y, ry1, _PROJ_BIN_W, min_gap_px=min_gap_y, max_density=0)
    valid_y_splits = (
        _validate_vertical_y_splits(lines, [mid for mid, _ in raw_y_gaps], x_tol)
        if raw_y_gaps
        else []
    )

    if valid_y_splits:
        return _build_vertical_band_groups(lines, valid_y_splits, med_char_w, x_tol, min_gap_y)

    # 縦貫大見出しが段間ガターを塞いでいる場合は一時分離して本文行の段分割を試行
    title_split = _try_split_band_with_spanning_title(lines, med_char_w, x_tol, min_gap_y)
    if title_split is not None:
        return title_split

    # 縦書き単段: ORDER が単調なら現行結果不変、破綻時のみ右→左へ修復
    if _is_monotonic_vertical_order(lines, page_w, med_char_w):
        return [(_bbox_of_lines(lines), list(lines))]
    repaired = _sort_lines_vertical(lines, med_char_w)
    return [(_bbox_of_lines(repaired), repaired)]


# ---------------------------------------------------------------------------
# ノイズ行の一時除外・最近傍帰属とメインエントリポイント
# ---------------------------------------------------------------------------

def _split_gutter_noise_lines(
    lines: List["StructuredLine"], is_vertical: bool
) -> Tuple[List["StructuredLine"], List["StructuredLine"]]:
    """
    ガター閉塞を引き起こす極小・低信頼度ノイズ行を一時分離する。
    通常の短セル（conf >= 0.35）は絶対に除外しない。
    """
    if len(lines) < 5:
        return list(lines), []

    med_th = _median_char_width(lines) if is_vertical else _median_line_height(lines)
    main_lines: List["StructuredLine"] = []
    noise_lines: List["StructuredLine"] = []

    for l in lines:
        if l.width <= 0 or l.height <= 0:
            noise_lines.append(l)
            continue
        is_tiny_low_conf = (
            l.conf < 0.35
            and (min(l.width, l.height) < med_th * 0.40 or len(l.text.strip()) <= 1)
        )
        if is_tiny_low_conf:
            noise_lines.append(l)
        else:
            main_lines.append(l)

    if not main_lines:
        return list(lines), []
    return main_lines, noise_lines


def _attach_noise_lines_to_groups(
    groups: List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]],
    noise_lines: List["StructuredLine"],
    is_vertical: bool,
) -> None:
    """一時除外したノイズ行を最近傍のカラムグループへ帰属させる。"""
    if not noise_lines or not groups:
        return
    for nl in noise_lines:
        ncx = nl.x + nl.width * 0.5
        ncy = nl.y + nl.height * 0.5
        best_gi = min(
            range(len(groups)),
            key=lambda gi: (
                max(0.0, groups[gi][0][0] - ncx, ncx - groups[gi][0][2])
                + max(0.0, groups[gi][0][1] - ncy, ncy - groups[gi][0][3])
            ),
        )
        groups[best_gi][1].append(nl)
        if not is_vertical:
            groups[best_gi] = (groups[best_gi][0], _sort_lines_horizontal(groups[best_gi][1]))


def _process_single_page_region(
    lines: List["StructuredLine"],
    region_bbox: Tuple[float, float, float, float],
    page_w: int,
    is_vertical: bool,
    table_blocks: Optional[List["XmlLayoutBlock"]] = None,
) -> List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]:
    """単一ページ（または見開き片側ページ）に対して Stage 2〜5 を実行する。"""
    if not lines:
        return []
    if is_vertical:
        return _reorder_vertical_region(lines, region_bbox, page_w)

    nodes = _apply_atomic_table_shielding(lines, is_vertical=False, table_blocks=table_blocks)
    return _recursive_xy_cut_horizontal(nodes, region_bbox, depth=0)


def _try_spread_split_vertical(
    main_lines: List["StructuredLine"],
    split_x: float,
    page_w: int,
    page_h: int,
    table_blocks: Optional[List["XmlLayoutBlock"]],
) -> Optional[List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]]:
    """縦書き見開きの中央空白が十分な場合に、右ページ→左ページ順で再帰処理する。"""
    left_half = [l for l in main_lines if (l.x + l.width * 0.5) < split_x]
    right_half = [l for l in main_lines if (l.x + l.width * 0.5) >= split_x]
    if len(left_half) < 2 or len(right_half) < 2:
        return None
    max_left_x2 = max(l.x + l.width for l in left_half)
    min_right_x1 = min(l.x for l in right_half)
    med_cw = _median_char_width(main_lines)
    if (min_right_x1 - max_left_x2) < max(med_cw * 0.8, 12.0):
        return None
    groups: List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]] = []
    groups.extend(
        _process_single_page_region(
            right_half, (split_x, 0.0, float(page_w), float(page_h)),
            page_w=int(page_w - split_x), is_vertical=True, table_blocks=table_blocks,
        )
    )
    groups.extend(
        _process_single_page_region(
            left_half, (0.0, 0.0, split_x, float(page_h)),
            page_w=int(split_x), is_vertical=True, table_blocks=table_blocks,
        )
    )
    return groups


def _try_spread_split_horizontal(
    main_lines: List["StructuredLine"],
    split_x: float,
    page_w: int,
    page_h: int,
    table_blocks: Optional[List["XmlLayoutBlock"]],
) -> Optional[List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]]:
    """横書き見開きを左ページ→右ページ→下部貫通バナー順で再帰処理する。"""
    body_spread, banner_lines = _extract_spread_bottom_banner(main_lines, split_x, page_h)
    left_half = [l for l in body_spread if (l.x + l.width * 0.5) < split_x]
    right_half = [l for l in body_spread if (l.x + l.width * 0.5) >= split_x]
    if not ((left_half and right_half) or banner_lines):
        return None
    groups: List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]] = []
    if left_half:
        left_tbs = [tb for tb in table_blocks if (tb.x1 + tb.x2) * 0.5 < split_x] if table_blocks else None
        groups.extend(
            _process_single_page_region(
                left_half, (0.0, 0.0, split_x, float(page_h)),
                page_w=int(split_x), is_vertical=False, table_blocks=left_tbs,
            )
        )
    if right_half:
        right_tbs = [tb for tb in table_blocks if (tb.x1 + tb.x2) * 0.5 >= split_x] if table_blocks else None
        groups.extend(
            _process_single_page_region(
                right_half, (split_x, 0.0, float(page_w), float(page_h)),
                page_w=int(page_w - split_x), is_vertical=False, table_blocks=right_tbs,
            )
        )
    if banner_lines:
        groups.append((_bbox_of_lines(banner_lines), banner_lines))
    return groups


def _try_spread_split(
    main_lines: List["StructuredLine"],
    page_w: int,
    page_h: int,
    is_vertical: bool,
    table_blocks: Optional[List["XmlLayoutBlock"]],
) -> Optional[List[Tuple[Tuple[float, float, float, float], List["StructuredLine"]]]]:
    """見開きページ判定（Stage 1）を行い、分割できた場合はグループリストを返す。"""
    if page_w <= page_h * 1.2:
        return None
    has_center_crossing = (
        any(
            (l.x < page_w * 0.45 and (l.x + l.width) > page_w * 0.55 and l.width >= page_w * 0.35)
            for l in main_lines
        )
        if is_vertical
        else any(_is_center_spanning_horizontal_line(l, page_w) for l in main_lines)
    )
    if has_center_crossing:
        return None
    split_x = _find_spread_center_split_x(main_lines, page_w, is_vertical=is_vertical)
    if is_vertical:
        return _try_spread_split_vertical(main_lines, split_x, page_w, page_h, table_blocks)
    return _try_spread_split_horizontal(main_lines, split_x, page_w, page_h, table_blocks)


def reorder_page_lines(
    lines: List["StructuredLine"],
    page_w: int,
    page_h: int,
    is_vertical: bool = False,
    table_blocks: Optional[List["XmlLayoutBlock"]] = None,
    obstacle_rects: Optional[List[Tuple[float, float, float, float]]] = None,
) -> List["StructuredLine"]:
    """
    H-XYCut++ (Hybrid Hierarchical Mask XY-Cut for CJK) により 1 ページ分の
    StructuredLine リストを論理的な読み順へ並べ替え、各行へ `column_id` と
    `column_bbox` を付与して返す。
    """
    _ = obstacle_rects  # カラム帰属は assign_regions_to_columns と連携して利用する
    if not lines:
        return []
    if len(lines) == 1 or page_w <= 0 or page_h <= 0:
        bbox = _bbox_of_lines(lines)
        for l in lines:
            l.column_id = 0
            l.column_bbox = bbox
        return list(lines)

    main_lines, noise_lines = _split_gutter_noise_lines(lines, is_vertical=is_vertical)
    full_bbox = (0.0, 0.0, float(page_w), float(page_h))

    groups = _try_spread_split(main_lines, page_w, page_h, is_vertical, table_blocks)
    if groups is None:
        groups = _process_single_page_region(
            main_lines, full_bbox, page_w=page_w, is_vertical=is_vertical, table_blocks=table_blocks
        )

    if noise_lines:
        _attach_noise_lines_to_groups(groups, noise_lines, is_vertical=is_vertical)

    # Stage 5 仕上げ: 各行へ column_id と column_bbox を付与して平坦化
    reordered: List["StructuredLine"] = []
    for col_id, (col_bbox, col_lines) in enumerate(groups):
        if not col_lines:
            continue
        actual_bbox = _bbox_of_lines(col_lines) if col_bbox == (0.0, 0.0, 0.0, 0.0) else col_bbox
        for l in col_lines:
            l.column_id = col_id
            l.column_bbox = actual_bbox
            reordered.append(l)
    return reordered


# ---------------------------------------------------------------------------
# 非テキスト領域（図版・数式等）への所属カラム ID 紐付け
# ---------------------------------------------------------------------------

def _collect_column_bboxes(
    ordered_lines: Sequence["StructuredLine"],
) -> Tuple[List[int], Dict[int, Tuple[float, float, float, float]]]:
    """ordered_lines から出現順にユニークな (column_id, column_bbox) を収集する。"""
    col_bboxes: Dict[int, Tuple[float, float, float, float]] = {}
    col_order: List[int] = []
    for l in ordered_lines:
        if l.is_visual_region:
            continue
        cid = l.column_id
        if cid not in col_bboxes:
            col_order.append(cid)
            col_bboxes[cid] = (
                l.column_bbox
                if l.column_bbox is not None
                else (float(l.x), float(l.y), float(l.x + l.width), float(l.y + l.height))
            )
    return col_order, col_bboxes


def _choose_region_column_id(
    reg: Any,
    col_order: Sequence[int],
    col_bboxes: Dict[int, Tuple[float, float, float, float]],
    is_vertical: bool,
) -> int:
    """非テキスト領域の主軸重なりと近接距離から最適な所属 column_id を返す。"""
    rx1 = float(getattr(reg, "x", 0))
    ry1 = float(getattr(reg, "y", 0))
    rw = float(getattr(reg, "width", 0))
    rh = float(getattr(reg, "height", 0))
    rx2, ry2 = rx1 + rw, ry1 + rh
    rcx, rcy = (rx1 + rx2) * 0.5, (ry1 + ry2) * 0.5

    overlaps: List[Tuple[int, float, float]] = []
    for cid in col_order:
        cx1, cy1, cx2, cy2 = col_bboxes[cid]
        if is_vertical:
            axis_ratio = max(0.0, min(ry2, cy2) - max(ry1, cy1)) / max(1.0, rh)
            dist = max(0.0, cx1 - rcx, rcx - cx2) + max(0.0, cy1 - rcy, rcy - cy2)
        else:
            axis_ratio = max(0.0, min(rx2, cx2) - max(rx1, cx1)) / max(1.0, rw)
            dist = max(0.0, cx1 - rcx, rcx - cx2) + max(0.0, cy1 - rcy, rcy - cy2) * 0.25
        overlaps.append((cid, axis_ratio, dist))

    strong = [item for item in overlaps if item[1] >= 0.25]
    if len(strong) == 1:
        return strong[0][0]
    if len(strong) >= 2:
        min_col_y1 = min(col_bboxes[item[0]][1] for item in strong)
        if rcy <= min_col_y1:
            return strong[0][0]
        max_col_y2 = max(col_bboxes[item[0]][3] for item in strong)
        if ry1 >= max_col_y2:
            return strong[-1][0]
        best_2d = min(
            strong,
            key=lambda item: (
                max(0.0, col_bboxes[item[0]][1] - rcy, rcy - col_bboxes[item[0]][3]),
                -item[1],
            ),
        )
        return best_2d[0]
    return min(overlaps, key=lambda item: item[2])[0]


def assign_regions_to_columns(
    regions: Sequence[Any],
    ordered_lines: Sequence["StructuredLine"],
    is_vertical: bool = False,
) -> None:
    """
    抽出された非テキスト領域（ExtractedVisualRegion 等）に、
    ordered_lines のカラム情報 (`column_id` / `column_bbox`) を参照して所属 `column_id` を付与する。
    """
    if not regions or not ordered_lines:
        return

    col_order, col_bboxes = _collect_column_bboxes(ordered_lines)
    if len(col_order) <= 1:
        only_cid = col_order[0] if col_order else 0
        for reg in regions:
            if hasattr(reg, "column_id"):
                reg.column_id = only_cid
        return

    for reg in regions:
        if hasattr(reg, "column_id"):
            reg.column_id = _choose_region_column_id(reg, col_order, col_bboxes, is_vertical)
