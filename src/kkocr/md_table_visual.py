"""
PageAutoFlow OpenCV 視覚的表解析モジュール（罫線・色境界・結合セル復元）

既存依存（numpy + opencv-python-headless）のみを用いたクリーンルーム独自実装。
以下のパイプラインで表 ROI 画像と OCR 行リストから GFM または EPUB 3.0 XHTML5 互換
HTML <table> を復元する:

1. 8K 高解像度対策（ROI 長辺 2400px 上限リサイズ解析 → 元座標へ逆変換）
2. グレースケール化（ダークモード反転対応）→ 適応二値化
3. 水平/垂直 MORPH_OPEN + かすれ補修 MORPH_CLOSE による罫線抽出
4. Sobel 勾配（行中央値プロファイル + 水平一様性厳格ガード）による色帯・交互縞の補助水平境界抽出
5. connectedComponentsWithStats + snap/join_tolerance 線分統合
6. 半有線表（三線表など）のテキスト列間ガターからの仮想垂直線補完・外枠補完
7. 原子グリッド R×C 構築 → 壁被覆率による Union-Find 連結 → 非矩形ガード再分割
8. OCR 行のセル割り当て（IoA 主指標 + 中心 L1 距離副指標）と同一セル内結合
9. 単一スパン・単一ヘッダ・改行なしは GFM、それ以外は整形式 HTML <table> へ自動切替
"""
from __future__ import annotations

import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import cv2
import numpy as np

from .md_text_utils import SENTENCE_END_CHARS, join_two_text_segments

# 8K 高解像度時のメモリ・速度抑制のための ROI 長辺上限 (px)
MAX_ROI_LONG_SIDE_PX = 2400

# 隣接原子セル間の壁あり判定に用いる罫線マスク被覆率閾値
WALL_COVERAGE_THRESHOLD = 0.60

# ダークモード判定に用いる ROI 中央値輝度閾値
DARK_MODE_LUMA_THRESHOLD = 120.0

# セル内箇条書き・明確な項目開始パターン（<br/> 挿入対象）
_RE_EXPLICIT_ITEM_START = re.compile(
    r"^(?:[・•▪▫■□●○◆◇▶▷※＊*]|[-‐–—]\s+|(?:\(?\d{1,2}[.)）]|[①-⑳]))"
)


@dataclass
class VisualTableCell:
    """視覚的格子解析で復元された1セルの情報。"""

    row: int
    col: int
    rowspan: int
    colspan: int
    bbox: Tuple[float, float, float, float]  # ページ実座標 (x1, y1, x2, y2)
    text: str = ""
    is_header: bool = False
    has_explicit_break: bool = False
    line_indices: List[int] = field(default_factory=list)
    image_rel_path: Optional[str] = None
    image_alt: str = ""


@dataclass
class VisualTableResult:
    """1つの表 ROI に対する視覚的解析結果。"""

    roi_bbox: Tuple[float, float, float, float]  # ページ実座標 (x1, y1, x2, y2)
    num_rows: int
    num_cols: int
    cells: List[VisualTableCell]
    table_text: str  # GFM または HTML <table> 文字列
    output_format: str  # "gfm" または "html"
    matched_line_indices: Set[int] = field(default_factory=set)
    header_row_count: int = 1
    used_scale: float = 1.0
    is_semi_ruled: bool = False
    repaired_non_rect_count: int = 0


# ---------------------------------------------------------------------------
# Union-Find（原子セル連結用）
# ---------------------------------------------------------------------------

class _UnionFind:
    """単純な経路圧縮・ランク付き Union-Find。"""

    def __init__(self, n: int) -> None:
        self.parent = list(range(n))
        self.rank = [0] * n

    def find(self, x: int) -> int:
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: int, b: int) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return
        if self.rank[ra] < self.rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if self.rank[ra] == self.rank[rb]:
            self.rank[ra] += 1


# ---------------------------------------------------------------------------
# 1. 画像切り出し・8K リサイズ・前処理
# ---------------------------------------------------------------------------

def _get_page_gray(page_img_ctx: Any) -> Optional[np.ndarray]:
    """PageImageContext（または numpy 配列）から 2D uint8 グレースケール配列を取得する。"""
    if page_img_ctx is None:
        return None
    if isinstance(page_img_ctx, np.ndarray):
        arr = page_img_ctx
        if arr.ndim == 2:
            return arr.astype(np.uint8, copy=False)
        if arr.ndim == 3:
            return cv2.cvtColor(arr, cv2.COLOR_BGR2GRAY)
        return None
    gray = getattr(page_img_ctx, "gray", None)
    if gray is not None and isinstance(gray, np.ndarray) and gray.ndim == 2:
        return gray
    return None


def _crop_and_scale_roi(
    page_gray: np.ndarray,
    roi_bbox: Tuple[float, float, float, float],
    max_long_side: int = MAX_ROI_LONG_SIDE_PX,
) -> Optional[Tuple[np.ndarray, Tuple[int, int, int, int], float]]:
    """
    ページ画像から ROI をクリップ切り出しし、長辺が max_long_side を超える場合は
    リサイズして (roi_gray_work, clipped_bbox_int, scale) を返す。
    """
    img_h, img_w = page_gray.shape[:2]
    x1 = max(0, min(img_w, int(round(roi_bbox[0]))))
    y1 = max(0, min(img_h, int(round(roi_bbox[1]))))
    x2 = max(0, min(img_w, int(round(roi_bbox[2]))))
    y2 = max(0, min(img_h, int(round(roi_bbox[3]))))

    roi_w = x2 - x1
    roi_h = y2 - y1
    if roi_w < 24 or roi_h < 24:
        return None

    crop = page_gray[y1:y2, x1:x2]
    long_side = max(roi_w, roi_h)
    scale = 1.0
    if long_side > max_long_side:
        scale = float(max_long_side) / float(long_side)
        new_w = max(1, int(round(roi_w * scale)))
        new_h = max(1, int(round(roi_h * scale)))
        work = cv2.resize(crop, (new_w, new_h), interpolation=cv2.INTER_AREA)
    else:
        work = crop.copy()

    return work, (x1, y1, x2, y2), scale


def _prepare_gray_for_lines(work_gray: np.ndarray) -> Tuple[np.ndarray, bool]:
    """
    ダークモード（中央値輝度が暗い背景）を検知して白黒反転し、
    白背景＋暗線・暗文字の標準極性グレースケール画像を返す。
    """
    med_luma = float(np.median(work_gray))
    is_dark = med_luma < DARK_MODE_LUMA_THRESHOLD
    if is_dark:
        return (255 - work_gray).astype(np.uint8), True
    return work_gray, False


# ---------------------------------------------------------------------------
# 2. 罫線抽出（MORPH_OPEN + MORPH_CLOSE）＆ Sobel 色境界抽出
# ---------------------------------------------------------------------------

def _extract_rule_masks(
    norm_gray: np.ndarray,
    baseline_work: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    適応二値化 → 水平/垂直 MORPH_OPEN → かすれ補修 MORPH_CLOSE により
    水平罫線マスクと垂直罫線マスクを抽出する。
    """
    work_h, work_w = norm_gray.shape[:2]

    # 適応二値化のブロックサイズは必ず 11 以上の奇数
    block_size = max(11, min(31, int(round(baseline_work * 0.9)) | 1))
    binary = cv2.adaptiveThreshold(
        norm_gray,
        255,
        cv2.ADAPTIVE_THRESH_MEAN_C,
        cv2.THRESH_BINARY_INV,
        block_size,
        8,
    )

    # 水平・垂直カーネル長（高解像度時の文字縦画誤検出を防ぐため baseline_work も考慮）
    h_len = max(25, int(work_w * 0.08))
    v_len = max(20, int(work_h * 0.08), int(round(baseline_work * 1.15)))
    h_len = min(h_len, max(12, work_w // 2))
    v_len = min(v_len, max(12, work_h // 2))

    h_open_k = cv2.getStructuringElement(cv2.MORPH_RECT, (h_len, 1))
    v_open_k = cv2.getStructuringElement(cv2.MORPH_RECT, (1, v_len))
    h_mask = cv2.morphologyEx(binary, cv2.MORPH_OPEN, h_open_k)
    v_mask = cv2.morphologyEx(binary, cv2.MORPH_OPEN, v_open_k)

    # かすれ補修（MORPH_CLOSE: 3〜5px）
    close_len = max(3, min(5, int(round(baseline_work * 0.22))))
    h_mask = cv2.morphologyEx(
        h_mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (close_len, 1))
    )
    v_mask = cv2.morphologyEx(
        v_mask, cv2.MORPH_CLOSE, cv2.getStructuringElement(cv2.MORPH_RECT, (1, close_len))
    )

    return h_mask, v_mask


def _find_gradient_peaks(
    abs_grad: np.ndarray, work_h: int, band_half: int, min_grad: float
) -> List[Tuple[float, int]]:
    """垂直勾配の局所極大ピーク候補を抽出して降順で返す。"""
    peaks: List[Tuple[float, int]] = []
    for y in range(band_half + 1, work_h - band_half - 1):
        val = float(abs_grad[y])
        if val >= min_grad and val >= float(abs_grad[y - 1]) and val >= float(abs_grad[y + 1]):
            peaks.append((val, y))
    peaks.sort(key=lambda item: item[0], reverse=True)
    return peaks


def _is_valid_color_band_y(
    y: int,
    norm_gray: np.ndarray,
    row_bg: np.ndarray,
    text_boxes_work: Sequence[Tuple[float, float, float, float]],
    band_half: int,
    min_step_diff: float,
) -> bool:
    """色帯境界候補 y が段差・テキスト非干渉・水平一様性の全ガードを満たすか判定する。"""
    work_h = norm_gray.shape[0]
    top_med = float(np.median(row_bg[max(0, y - band_half) : y]))
    bot_med = float(np.median(row_bg[y + 1 : min(work_h, y + 1 + band_half)]))
    signed_diff = bot_med - top_med
    if abs(signed_diff) < min_step_diff:
        return False

    for _tx1, ty1, _tx2, ty2 in text_boxes_work:
        margin = max(2.0, (ty2 - ty1) * 0.22)
        if (ty1 + margin) < float(y) < (ty2 - margin):
            return False

    top_strip = np.median(norm_gray[max(0, y - band_half) : y, :].astype(np.float32), axis=0)
    bot_strip = np.median(
        norm_gray[y + 1 : min(work_h, y + 1 + band_half), :].astype(np.float32), axis=0
    )
    sign = 1.0 if signed_diff > 0 else -1.0
    consistent_ratio = float(np.mean(((bot_strip - top_strip) * sign) >= (min_step_diff * 0.65)))
    return consistent_ratio >= 0.55


def _extract_color_band_horizontal_segments(
    norm_gray: np.ndarray,
    text_boxes_work: Sequence[Tuple[float, float, float, float]],
    baseline_work: float,
    existing_h_ys: Sequence[float],
    snap_tol: float,
) -> List[Tuple[float, float, float, float]]:
    """
    色帯ヘッダや交互縞（Zebra striping）の背景輝度段差を Sobel 勾配から抽出し、
    厳格ガードを満たす補助水平境界線分 (x1, y, x2, y) を返す。
    """
    work_h, work_w = norm_gray.shape[:2]
    if work_h < 20 or work_w < 30:
        return []

    row_bg = np.percentile(norm_gray, 75, axis=1).astype(np.float32)
    abs_grad = np.abs(cv2.Sobel(row_bg.reshape(-1, 1), cv2.CV_32F, 0, 1, ksize=3).reshape(-1))
    band_half = max(3, min(6, int(round(baseline_work * 0.25))))
    min_step_diff = 8.0

    peaks = _find_gradient_peaks(abs_grad, work_h, band_half, min_grad=12.0)
    if not peaks:
        return []

    selected_ys: List[int] = []
    min_peak_dist = max(6, int(round(baseline_work * 0.45)))
    for _, y in peaks:
        if any(abs(y - sy) < min_peak_dist for sy in selected_ys):
            continue
        if any(abs(float(y) - ey) <= snap_tol * 1.5 for ey in existing_h_ys):
            continue
        if _is_valid_color_band_y(y, norm_gray, row_bg, text_boxes_work, band_half, min_step_diff):
            selected_ys.append(y)

    if not selected_ys:
        return []

    selected_ys.sort()
    aux_segments: List[Tuple[float, float, float, float]] = []
    for y in selected_ys:
        top_strip = np.median(norm_gray[max(0, y - band_half) : y, :].astype(np.float32), axis=0)
        bot_strip = np.median(
            norm_gray[y + 1 : min(work_h, y + 1 + band_half), :].astype(np.float32), axis=0
        )
        col_diff = bot_strip - top_strip
        sign = 1.0 if float(np.median(col_diff)) > 0 else -1.0
        xs = np.where((col_diff * sign) >= (min_step_diff * 0.5))[0]
        if len(xs) >= 2:
            aux_segments.append((float(xs[0]), float(y), float(xs[-1]), float(y)))
    return aux_segments


# ---------------------------------------------------------------------------
# 3. 連結成分からの線分抽出と snap/join_tolerance 統合
# ---------------------------------------------------------------------------

def _extract_segments_from_mask(
    mask: np.ndarray,
    orientation: str,
    baseline_work: float,
) -> List[Tuple[float, float, float, float]]:
    """
    二値罫線マスクから cv2.connectedComponentsWithStats で線分 (x1, y1, x2, y2) を抽出する。
    """
    work_h, work_w = mask.shape[:2]
    num_labels, _, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    segments: List[Tuple[float, float, float, float]] = []

    max_thickness = max(10, int(round(baseline_work * 0.65)))
    min_h_len = max(15, int(work_w * 0.05))
    min_v_len = max(15, int(work_h * 0.05))

    for label in range(1, num_labels):
        x = int(stats[label, cv2.CC_STAT_LEFT])
        y = int(stats[label, cv2.CC_STAT_TOP])
        w = int(stats[label, cv2.CC_STAT_WIDTH])
        h = int(stats[label, cv2.CC_STAT_HEIGHT])

        if orientation == "h":
            if w < min_h_len or h > max_thickness:
                continue
            y_mid = y + h * 0.5
            segments.append((float(x), y_mid, float(x + w), y_mid))
        else:
            if h < min_v_len or w > max_thickness:
                continue
            x_mid = x + w * 0.5
            segments.append((x_mid, float(y), x_mid, float(y + h)))

    return segments


def _filter_spurious_vertical_segments(
    raw_v_segs: Sequence[Tuple[float, float, float, float]],
    norm_gray: np.ndarray,
    v_mask: np.ndarray,
    text_boxes_work: Sequence[Tuple[float, float, float, float]],
    baseline_work: float,
) -> List[Tuple[float, float, float, float]]:
    """
    色帯背景＋白抜き文字の行などで adaptiveThreshold が生成する偽の垂直線分を除去する。
    表全体の 45% 未満の長さしかない短い垂直線分について、以下のいずれかに該当すれば棄却し、
    v_mask 上の該当領域も消去する:
    1. OCR テキスト行の水平区間内（±pad）かつ Y 方向が重なる（文字縦画・白抜き文字間の隙間）
    2. 元画像において左右近傍の暗い側より明確に暗い「細い暗線（谷）」になっていない
    """
    if not raw_v_segs:
        return []

    work_h, work_w = norm_gray.shape[:2]
    long_span_thresh = work_h * 0.45
    offset_d = max(4, int(round(baseline_work * 0.25)))
    min_valley_contrast = 8.0
    clear_half = max(2, int(round(baseline_work * 0.15)))
    text_x_pad = max(3.0, baseline_work * 0.20)

    kept: List[Tuple[float, float, float, float]] = []
    for seg in raw_v_segs:
        x1, y1, x2, y2 = seg
        seg_h = abs(y2 - y1)
        if seg_h >= long_span_thresh:
            kept.append(seg)
            continue

        x_mid = (x1 + x2) * 0.5
        sy1 = min(y1, y2)
        sy2 = max(y1, y2)
        ix = max(0, min(work_w - 1, int(round(x_mid))))
        iy1 = max(0, int(round(sy1)))
        iy2 = min(work_h, int(round(sy2)))
        if iy2 <= iy1:
            continue

        # ガード1: OCR テキスト行の内部・直近を通る短い垂直線は文字由来ノイズとして棄却
        hits_text_interior = False
        for tx1, ty1, tx2, ty2 in text_boxes_work:
            if (tx1 - text_x_pad) <= x_mid <= (tx2 + text_x_pad):
                y_ov = min(sy2, ty2) - max(sy1, ty1)
                if y_ov >= max(4.0, (ty2 - ty1) * 0.35):
                    hits_text_interior = True
                    break
        if hits_text_interior:
            v_mask[iy1:iy2, max(0, ix - clear_half) : min(work_w, ix + clear_half + 1)] = 0
            continue

        lx0 = max(0, ix - offset_d - 2)
        lx1 = max(lx0 + 1, ix - offset_d + 1)
        rx0 = min(work_w - 1, ix + offset_d - 1)
        rx1 = min(work_w, max(rx0 + 1, ix + offset_d + 2))

        line_luma = float(np.median(norm_gray[iy1:iy2, max(0, ix - 1) : min(work_w, ix + 2)]))
        left_luma = float(np.median(norm_gray[iy1:iy2, lx0:lx1]))
        right_luma = float(np.median(norm_gray[iy1:iy2, rx0:rx1]))

        # ガード2: 本物の細い暗線なら左右両側の背景より明確に暗い
        if (min(left_luma, right_luma) - line_luma) >= min_valley_contrast:
            kept.append(seg)
        else:
            # 偽線分が v_mask 被覆率判定に残らないよう消去
            v_mask[iy1:iy2, max(0, ix - clear_half) : min(work_w, ix + clear_half + 1)] = 0

    return kept


def _merge_parallel_segments(
    segments: Sequence[Tuple[float, float, float, float]],
    orientation: str,
    snap_tol: float,
    join_tol: float,
) -> Tuple[List[float], List[Tuple[float, float, float, float]]]:
    """
    pdfplumber 方式の snap/join_tolerance で近接平行線を同一座標へ統合し、
    分断された同一線上の線分を連結する。

    戻り値: (ソート済み代表座標リスト, 統合後線分リスト)
    """
    if not segments:
        return [], []

    # (主座標, 区間開始, 区間終了) へ正規化
    items: List[Tuple[float, float, float]] = []
    for x1, y1, x2, y2 in segments:
        if orientation == "h":
            coord = (y1 + y2) * 0.5
            start, end = min(x1, x2), max(x1, x2)
        else:
            coord = (x1 + x2) * 0.5
            start, end = min(y1, y2), max(y1, y2)
        if end > start:
            items.append((coord, start, end))

    if not items:
        return [], []

    items.sort(key=lambda it: it[0])

    # 1. snap_tol 以内の平行線をクラスタリング
    clusters: List[List[Tuple[float, float, float]]] = []
    for it in items:
        if clusters:
            cur = clusters[-1]
            # 長さ加重平均座標との距離で判定
            total_len = sum(e - s for _, s, e in cur)
            rep = sum(c * (e - s) for c, s, e in cur) / max(1e-6, total_len)
            if abs(it[0] - rep) <= snap_tol:
                cur.append(it)
                continue
        clusters.append([it])

    coords: List[float] = []
    merged_segments: List[Tuple[float, float, float, float]] = []

    # 2. 各クラスタ内で join_tol 以内の分断線分を連結
    for cur in clusters:
        total_len = sum(e - s for _, s, e in cur)
        rep = sum(c * (e - s) for c, s, e in cur) / max(1e-6, total_len)
        intervals = sorted((s, e) for _, s, e in cur)
        joined: List[Tuple[float, float]] = []
        for s, e in intervals:
            if joined and s <= joined[-1][1] + join_tol:
                joined[-1] = (joined[-1][0], max(joined[-1][1], e))
            else:
                joined.append((s, e))

        coords.append(rep)
        for s, e in joined:
            if orientation == "h":
                merged_segments.append((s, rep, e, rep))
            else:
                merged_segments.append((rep, s, rep, e))

    return coords, merged_segments


# ---------------------------------------------------------------------------
# 4. 半有線表の仮想垂直線補完・外枠補完
# ---------------------------------------------------------------------------

def _group_boxes_into_rows(
    text_boxes_work: Sequence[Tuple[float, float, float, float]], y_tol: float
) -> List[List[Tuple[float, float, float, float]]]:
    """テキストボックスを Y 座標の近さで簡易行グループへまとめる。"""
    sorted_boxes = sorted(
        text_boxes_work, key=lambda box: ((box[1] + box[3]) * 0.5, box[0])
    )
    row_groups: List[List[Tuple[float, float, float, float]]] = []
    row_cys: List[float] = []
    for box in sorted_boxes:
        cy = (box[1] + box[3]) * 0.5
        if row_groups and abs(cy - row_cys[-1]) <= y_tol:
            row_groups[-1].append(box)
            n = len(row_groups[-1])
            row_cys[-1] = (row_cys[-1] * (n - 1) + cy) / n
        else:
            row_groups.append([box])
            row_cys.append(cy)
    return row_groups


def _has_cooccurring_overlap(
    clusters: Sequence[Dict[str, Any]], ov_cands: Sequence[Tuple[int, float]]
) -> bool:
    """重複候補の2クラスタ以上が同一行で共起しているか判定する。"""
    for i in range(len(ov_cands)):
        for j in range(i + 1, len(ov_cands)):
            if not clusters[ov_cands[i][0]]["rows"].isdisjoint(clusters[ov_cands[j][0]]["rows"]):
                return True
    return False


def _pick_target_x_cluster(
    clusters: Sequence[Dict[str, Any]],
    r_id: int,
    x1: float,
    x2: float,
    near_tol: float,
) -> Tuple[Optional[int], bool]:
    """(x1, x2) のマージ先クラスタインデックスとスキップ要否を返す。"""
    ov_cands: List[Tuple[int, float]] = []
    near_cands: List[Tuple[int, float]] = []
    for idx, cl in enumerate(clusters):
        if r_id in cl["rows"]:
            continue
        ov = min(x2, cl["right"]) - max(x1, cl["left"])
        if ov > 0.0:
            ov_cands.append((idx, ov))
        else:
            gap = max(x1 - cl["right"], cl["left"] - x2)
            if gap <= near_tol:
                near_cands.append((idx, gap))

    if len(ov_cands) >= 2:
        ov_cands.sort(key=lambda t: t[1], reverse=True)
        if _has_cooccurring_overlap(clusters, ov_cands):
            return None, True
    if ov_cands:
        ov_cands.sort(key=lambda t: t[1], reverse=True)
        return ov_cands[0][0], False
    if near_cands:
        near_cands.sort(key=lambda t: t[1])
        cand = near_cands[0][0]
        new_l = min(clusters[cand]["left"], x1)
        new_r = max(clusters[cand]["right"], x2)
        conflict = any(
            k != cand and min(new_r, c["right"]) - max(new_l, c["left"]) > 2.0
            for k, c in enumerate(clusters)
        )
        if not conflict:
            return cand, False
    return None, False


def _merge_disjoint_overlapping_clusters(
    clusters: List[Dict[str, Any]],
) -> List[Tuple[float, float]]:
    """非共起で重複する列クラスタ同士を統合し (left, right) リストを返す。"""
    clusters.sort(key=lambda c: c["left"])
    merged: List[Dict[str, Any]] = []
    for cl in clusters:
        if (
            merged
            and merged[-1]["rows"].isdisjoint(cl["rows"])
            and min(merged[-1]["right"], cl["right"]) - max(merged[-1]["left"], cl["left"]) > 0.0
        ):
            merged[-1]["left"] = min(merged[-1]["left"], cl["left"])
            merged[-1]["right"] = max(merged[-1]["right"], cl["right"])
            merged[-1]["rows"].update(cl["rows"])
        else:
            merged.append(cl)
    return [(cl["left"], cl["right"]) for cl in merged]


def _cluster_text_x_columns(
    text_boxes_work: Sequence[Tuple[float, float, float, float]],
    baseline_work: float,
) -> List[Tuple[float, float]]:
    """
    半有線表（三線表など）向けに、テキスト行の水平区間 [x1, x2] から
    列区間リスト [(col_left, col_right), ...] を構築する。
    """
    if len(text_boxes_work) < 2:
        return []

    row_groups = _group_boxes_into_rows(text_boxes_work, max(4.0, baseline_work * 0.5))
    items: List[Tuple[int, float, float, float, bool]] = [
        (r_id, x1, x2, max(1.0, x2 - x1), len(grp) >= 2)
        for r_id, grp in enumerate(row_groups)
        for x1, _, x2, _ in grp
    ]
    items.sort(key=lambda it: (0 if it[4] else 1, it[3], it[1]))
    near_tol = max(4.0, baseline_work * 0.35)

    clusters: List[Dict[str, Any]] = []
    for r_id, x1, x2, _w, _is_multi in items:
        target, should_skip = _pick_target_x_cluster(clusters, r_id, x1, x2, near_tol)
        if should_skip:
            continue
        if target is not None:
            cl = clusters[target]
            cl["left"] = min(cl["left"], x1)
            cl["right"] = max(cl["right"], x2)
            cl["rows"].add(r_id)
        else:
            clusters.append({"left": x1, "right": x2, "rows": {r_id}})

    return _merge_disjoint_overlapping_clusters(clusters)


def _complete_grid_axes(
    h_coords: List[float],
    h_segments: List[Tuple[float, float, float, float]],
    v_coords: List[float],
    v_segments: List[Tuple[float, float, float, float]],
    text_boxes_work: Sequence[Tuple[float, float, float, float]],
    work_w: int,
    work_h: int,
    baseline_work: float,
    snap_tol: float,
) -> Tuple[List[float], List[Tuple[float, float, float, float]], List[float], List[Tuple[float, float, float, float]], bool]:
    """
    半有線表（水平線 >= 3 かつ垂直線 <= 1）への仮想垂直線補完、および
    外枠の左右・上下が欠けているオープンサイド表・色帯表の外枠補完を行う。
    """
    is_semi_ruled = False
    new_h_coords = list(h_coords)
    new_h_segs = list(h_segments)
    new_v_coords = list(v_coords)
    new_v_segs = list(v_segments)

    # テキストの上下左右外接範囲
    if text_boxes_work:
        txt_min_x = min(b[0] for b in text_boxes_work)
        txt_min_y = min(b[1] for b in text_boxes_work)
        txt_max_x = max(b[2] for b in text_boxes_work)
        txt_max_y = max(b[3] for b in text_boxes_work)
    else:
        txt_min_x, txt_min_y, txt_max_x, txt_max_y = 0.0, 0.0, float(work_w), float(work_h)

    # 1. 上下外枠の補完（交互縞表や ROI 切り出しで最上行の上・最下行の下の水平線が欠けている場合）
    # 垂直線の上端・下端が既存の上下水平線でピタッと閉じている有線表では、
    # 外枠外の単位・注釈テキストを仮想行として飲み込まないよう補完しない
    if len(new_h_coords) >= 1 and text_boxes_work:
        top_closed = False
        bot_closed = False
        if len(new_h_coords) >= 2 and len(new_v_coords) >= 2 and new_v_segs:
            min_v_y = min(min(s[1], s[3]) for s in new_v_segs)
            max_v_y = max(max(s[1], s[3]) for s in new_v_segs)
            v_end_tol = max(snap_tol * 1.5, baseline_work * 0.35)
            top_closed = min_v_y >= new_h_coords[0] - v_end_tol
            bot_closed = max_v_y <= new_h_coords[-1] + v_end_tol

        h_x1 = min((min(s[0], s[2]) for s in new_h_segs), default=txt_min_x)
        h_x2 = max((max(s[0], s[2]) for s in new_h_segs), default=txt_max_x)
        h_x1 = min(h_x1, max(0.0, txt_min_x - 4.0))
        h_x2 = max(h_x2, min(float(work_w), txt_max_x + 4.0))

        min_row_h = max(8.0, baseline_work * 0.5)
        if not top_closed and txt_min_y < new_h_coords[0] - min_row_h * 0.6:
            top_y = max(0.0, txt_min_y - max(2.0, baseline_work * 0.15))
            new_h_coords.insert(0, top_y)
            new_h_segs.append((h_x1, top_y, h_x2, top_y))
        if not bot_closed and txt_max_y > new_h_coords[-1] + min_row_h * 0.6:
            bot_y = min(float(work_h - 1), txt_max_y + max(2.0, baseline_work * 0.15))
            new_h_coords.append(bot_y)
            new_h_segs.append((h_x1, bot_y, h_x2, bot_y))

    if len(new_h_coords) < 2:
        return new_h_coords, new_h_segs, new_v_coords, new_v_segs, is_semi_ruled

    y_top = new_h_coords[0]
    y_bot = new_h_coords[-1]

    # 2. 半有線表（水平線 >= 3 かつ内部垂直線なし：三線表・外枠のみ表・色帯表）の仮想垂直線補完
    if len(new_h_coords) >= 3 and text_boxes_work:
        col_intervals = _cluster_text_x_columns(text_boxes_work, baseline_work)
        if len(col_intervals) >= 2:
            inner_v_lines = [
                vx
                for vx in new_v_coords
                if (col_intervals[0][1] - snap_tol) < vx < (col_intervals[-1][0] + snap_tol)
            ]
            if len(new_v_coords) <= 1 or len(inner_v_lines) == 0:
                is_semi_ruled = True
                h_x1 = min((min(s[0], s[2]) for s in new_h_segs), default=txt_min_x)
                h_x2 = max((max(s[0], s[2]) for s in new_h_segs), default=txt_max_x)
                left_edge = max(0.0, min(h_x1, col_intervals[0][0] - 4.0))
                right_edge = min(float(work_w - 1), max(h_x2, col_intervals[-1][1] + 4.0))

                virtual_xs: List[float] = [left_edge]
                for i in range(len(col_intervals) - 1):
                    gutter_x = (col_intervals[i][1] + col_intervals[i + 1][0]) * 0.5
                    virtual_xs.append(gutter_x)
                virtual_xs.append(right_edge)

                # 既存の垂直線（外枠等）があれば近接位置を優先して統合
                for vx in virtual_xs:
                    if not any(abs(vx - ev) <= snap_tol * 1.5 for ev in new_v_coords):
                        new_v_coords.append(vx)
                        new_v_segs.append((vx, y_top, vx, y_bot))
                new_v_coords.sort()

    # 3. オープンサイド表（内部垂直線はあるが左右外枠だけ欠けている場合）の外枠補完
    if not is_semi_ruled and len(new_v_coords) >= 1 and text_boxes_work:
        h_x1 = min((min(s[0], s[2]) for s in new_h_segs), default=txt_min_x)
        h_x2 = max((max(s[0], s[2]) for s in new_h_segs), default=txt_max_x)
        min_col_w = max(10.0, baseline_work * 0.6)

        if txt_min_x < new_v_coords[0] - min_col_w * 0.5:
            left_x = max(0.0, min(h_x1, txt_min_x - 4.0))
            new_v_coords.insert(0, left_x)
            new_v_segs.append((left_x, y_top, left_x, y_bot))
        if txt_max_x > new_v_coords[-1] + min_col_w * 0.5:
            right_x = min(float(work_w - 1), max(h_x2, txt_max_x + 4.0))
            new_v_coords.append(right_x)
            new_v_segs.append((right_x, y_top, right_x, y_bot))

    # 4. 軸座標の極細スリット整理
    min_gap = max(6.0, baseline_work * 0.35)
    new_h_coords = _dedup_close_axis_coords(new_h_coords, min_gap)
    new_v_coords = _dedup_close_axis_coords(new_v_coords, min_gap)

    return new_h_coords, new_h_segs, new_v_coords, new_v_segs, is_semi_ruled


def _dedup_close_axis_coords(coords: Sequence[float], min_gap: float) -> List[float]:
    """ソート済み軸座標列から min_gap 未満の極近接線を平均統合して除去する。"""
    if not coords:
        return []
    sorted_c = sorted(coords)
    groups: List[List[float]] = [[sorted_c[0]]]
    for c in sorted_c[1:]:
        if c - groups[-1][-1] < min_gap:
            groups[-1].append(c)
        else:
            groups.append([c])
    return [sum(g) / len(g) for g in groups]


# ---------------------------------------------------------------------------
# 5. 原子グリッド・壁被覆率・Union-Find・非矩形ガード
# ---------------------------------------------------------------------------

def _segment_coverage_on_interval(
    segments: Sequence[Tuple[float, float, float, float]],
    orientation: str,
    axis_pos: float,
    span_start: float,
    span_end: float,
    axis_tol: float,
) -> float:
    """
    統合済み線分リスト上で、指定軸座標 axis_pos の区間 [span_start, span_end] が
    どれだけ線分で被覆されているか（0.0〜1.0）を計算する。
    """
    length = span_end - span_start
    if length <= 1e-3:
        return 1.0

    intervals: List[Tuple[float, float]] = []
    for x1, y1, x2, y2 in segments:
        if orientation == "h":
            pos = (y1 + y2) * 0.5
            if abs(pos - axis_pos) > axis_tol:
                continue
            s, e = max(span_start, min(x1, x2)), min(span_end, max(x1, x2))
        else:
            pos = (x1 + x2) * 0.5
            if abs(pos - axis_pos) > axis_tol:
                continue
            s, e = max(span_start, min(y1, y2)), min(span_end, max(y1, y2))
        if e > s:
            intervals.append((s, e))

    if not intervals:
        return 0.0

    intervals.sort()
    covered = 0.0
    cur_s, cur_e = intervals[0]
    for s, e in intervals[1:]:
        if s <= cur_e:
            cur_e = max(cur_e, e)
        else:
            covered += cur_e - cur_s
            cur_s, cur_e = s, e
    covered += cur_e - cur_s
    return min(1.0, covered / length)


def _mask_coverage_on_interval(
    mask: np.ndarray,
    orientation: str,
    axis_pos: float,
    span_start: float,
    span_end: float,
    band_half: int,
) -> float:
    """
    罫線二値マスク上で、指定軸座標 axis_pos ± band_half の帯域が
    区間 [span_start, span_end] をどれだけ被覆しているか（0.0〜1.0）を計算する。
    """
    h, w = mask.shape[:2]
    if orientation == "h":
        y0 = max(0, int(round(axis_pos)) - band_half)
        y1 = min(h, int(round(axis_pos)) + band_half + 1)
        x0 = max(0, int(round(span_start)))
        x1 = min(w, int(round(span_end)))
        if y1 <= y0 or x1 <= x0:
            return 0.0
        strip = mask[y0:y1, x0:x1]
        return float(np.mean(np.any(strip > 0, axis=0)))
    else:
        x0 = max(0, int(round(axis_pos)) - band_half)
        x1 = min(w, int(round(axis_pos)) + band_half + 1)
        y0 = max(0, int(round(span_start)))
        y1 = min(h, int(round(span_end)))
        if x1 <= x0 or y1 <= y0:
            return 0.0
        strip = mask[y0:y1, x0:x1]
        return float(np.mean(np.any(strip > 0, axis=1)))


def _compute_internal_wall_maps(
    y_coords: Sequence[float],
    x_coords: Sequence[float],
    h_segments: Sequence[Tuple[float, float, float, float]],
    v_segments: Sequence[Tuple[float, float, float, float]],
    h_mask: np.ndarray,
    v_mask: np.ndarray,
    snap_tol: float,
    wall_threshold: float,
) -> Tuple[
    Dict[Tuple[int, int], float],
    Dict[Tuple[int, int], bool],
    Dict[Tuple[int, int], float],
    Dict[Tuple[int, int], bool],
]:
    """原子グリッドの内部垂直・水平壁の被覆率および採用フラグを算出する。"""
    num_rows = len(y_coords) - 1
    num_cols = len(x_coords) - 1
    axis_tol = max(3.0, snap_tol * 1.25)
    band_half = max(2, int(round(snap_tol)))

    v_wall_cov: Dict[Tuple[int, int], float] = {}
    v_wall_active: Dict[Tuple[int, int], bool] = {}
    for r in range(num_rows):
        y0, y1 = y_coords[r], y_coords[r + 1]
        for c in range(1, num_cols):
            x_pos = x_coords[c]
            cov = max(
                _segment_coverage_on_interval(v_segments, "v", x_pos, y0, y1, axis_tol),
                _mask_coverage_on_interval(v_mask, "v", x_pos, y0, y1, band_half),
            )
            v_wall_cov[(r, c)] = cov
            v_wall_active[(r, c)] = cov >= wall_threshold

    h_wall_cov: Dict[Tuple[int, int], float] = {}
    h_wall_active: Dict[Tuple[int, int], bool] = {}
    for r in range(1, num_rows):
        y_pos = y_coords[r]
        for c in range(num_cols):
            x0, x1 = x_coords[c], x_coords[c + 1]
            cov = max(
                _segment_coverage_on_interval(h_segments, "h", y_pos, x0, x1, axis_tol),
                _mask_coverage_on_interval(h_mask, "h", y_pos, x0, x1, band_half),
            )
            h_wall_cov[(r, c)] = cov
            h_wall_active[(r, c)] = cov >= wall_threshold

    return v_wall_cov, v_wall_active, h_wall_cov, h_wall_active


def _partition_merged_cells_once(
    num_rows: int,
    num_cols: int,
    v_wall_active: Dict[Tuple[int, int], bool],
    h_wall_active: Dict[Tuple[int, int], bool],
) -> Tuple[List[Tuple[int, int, int, int]], List[Set[Tuple[int, int]]]]:
    """現在の壁配置で Union-Find 連結を行い、矩形セル群と非矩形連結成分へ分類する。"""
    uf = _UnionFind(num_rows * num_cols)
    for (r, c), active in v_wall_active.items():
        if not active:
            uf.union(r * num_cols + (c - 1), r * num_cols + c)
    for (r, c), active in h_wall_active.items():
        if not active:
            uf.union((r - 1) * num_cols + c, r * num_cols + c)

    comp_cells: Dict[int, List[Tuple[int, int]]] = {}
    for r in range(num_rows):
        for c in range(num_cols):
            comp_cells.setdefault(uf.find(r * num_cols + c), []).append((r, c))

    non_rect_comps: List[Set[Tuple[int, int]]] = []
    rect_list: List[Tuple[int, int, int, int]] = []
    for members in comp_cells.values():
        r_min = min(r for r, _ in members)
        r_max = max(r for r, _ in members)
        c_min = min(c for _, c in members)
        c_max = max(c for _, c in members)
        rowspan = r_max - r_min + 1
        colspan = c_max - c_min + 1
        if len(members) != rowspan * colspan:
            non_rect_comps.append(set(members))
        else:
            rect_list.append((r_min, c_min, rowspan, colspan))
    return rect_list, non_rect_comps


def _revive_best_walls_for_non_rect(
    non_rect_comps: Sequence[Set[Tuple[int, int]]],
    v_wall_cov: Dict[Tuple[int, int], float],
    v_wall_active: Dict[Tuple[int, int], bool],
    h_wall_cov: Dict[Tuple[int, int], float],
    h_wall_active: Dict[Tuple[int, int], bool],
) -> int:
    """各非矩形連結成分内の未採用壁から被覆率最大の壁を復活させ、復活数を返す。"""
    revived = 0
    for member_set in non_rect_comps:
        best_wall: Optional[Tuple[float, str, Tuple[int, int]]] = None
        for (r, c), active in v_wall_active.items():
            if not active and (r, c - 1) in member_set and (r, c) in member_set:
                cand = (v_wall_cov[(r, c)], "v", (r, c))
                if best_wall is None or cand[0] > best_wall[0]:
                    best_wall = cand
        for (r, c), active in h_wall_active.items():
            if not active and (r - 1, c) in member_set and (r, c) in member_set:
                cand = (h_wall_cov[(r, c)], "h", (r, c))
                if best_wall is None or cand[0] > best_wall[0]:
                    best_wall = cand
        if best_wall is not None:
            _, kind, key = best_wall
            if kind == "v":
                v_wall_active[key] = True
            else:
                h_wall_active[key] = True
            revived += 1
    return revived


def _build_merged_cells_with_non_rect_guard(
    y_coords: Sequence[float],
    x_coords: Sequence[float],
    h_segments: Sequence[Tuple[float, float, float, float]],
    v_segments: Sequence[Tuple[float, float, float, float]],
    h_mask: np.ndarray,
    v_mask: np.ndarray,
    snap_tol: float,
    wall_threshold: float = WALL_COVERAGE_THRESHOLD,
) -> Tuple[List[Tuple[int, int, int, int]], int]:
    """
    原子グリッド R×C から壁被覆率ベースで Union-Find 連結を行い、
    非矩形成分が発生した場合は内部未採用壁のうち被覆率最大の壁を復活させて
    再分割する（全セルが有効な矩形になるまで収束させる）。

    戻り値: ([(r_min, c_min, rowspan, colspan), ...], 非矩形修復回数)
    """
    num_rows = len(y_coords) - 1
    num_cols = len(x_coords) - 1
    if num_rows < 1 or num_cols < 1:
        return [], 0

    v_wall_cov, v_wall_active, h_wall_cov, h_wall_active = _compute_internal_wall_maps(
        y_coords, x_coords, h_segments, v_segments, h_mask, v_mask, snap_tol, wall_threshold
    )

    repaired_count = 0
    max_iters = num_rows * num_cols + 4

    for _ in range(max_iters):
        rect_list, non_rect_comps = _partition_merged_cells_once(
            num_rows, num_cols, v_wall_active, h_wall_active
        )
        if not non_rect_comps:
            rect_list.sort(key=lambda t: (t[0], t[1]))
            return rect_list, repaired_count

        revived = _revive_best_walls_for_non_rect(
            non_rect_comps, v_wall_cov, v_wall_active, h_wall_cov, h_wall_active
        )
        if revived == 0:
            break
        repaired_count += revived

    # 安全フォールバック（万一ループ上限に達した場合は 1x1 原子セルを返す）
    fallback = [(r, c, 1, 1) for r in range(num_rows) for c in range(num_cols)]
    return fallback, repaired_count


# ---------------------------------------------------------------------------
# 6. OCR テキスト行のセル割り当て（IoA 主 + 中心 L1 副）とセル内結合
# ---------------------------------------------------------------------------

def _assign_lines_to_cells(
    cells: List[VisualTableCell],
    lines: Sequence[Any],
    candidate_line_indices: Sequence[int],
    table_bbox: Tuple[float, float, float, float],
    baseline_thickness: float,
) -> Set[int]:
    """
    OCR テキスト行群を各セルへ IoA（テキスト面積重複率）主指標＋中心 L1 距離副指標で割り当てる。
    """
    tx1, ty1, tx2, ty2 = table_bbox
    margin = max(6.0, baseline_thickness * 0.45)
    matched: Set[int] = set()

    for idx in candidate_line_indices:
        line = lines[idx]
        text = (getattr(line, "text", "") or "").strip()
        if not text:
            continue

        lx1 = float(line.x)
        ly1 = float(line.y)
        lx2 = lx1 + max(1.0, float(line.width))
        ly2 = ly1 + max(1.0, float(line.height))
        l_area = max(1.0, (lx2 - lx1) * (ly2 - ly1))
        lcx = (lx1 + lx2) * 0.5
        lcy = (ly1 + ly2) * 0.5

        # 表全体矩形との重なりを確認（表外の並走本文を誤巻き込みしない）
        t_inter_w = max(0.0, min(lx2, tx2 + margin) - max(lx1, tx1 - margin))
        t_inter_h = max(0.0, min(ly2, ty2 + margin) - max(ly1, ty1 - margin))
        t_ioa = (t_inter_w * t_inter_h) / l_area
        if t_ioa < 0.35:
            continue

        best_cell: Optional[VisualTableCell] = None
        best_ioa = 0.0
        best_l1 = float("inf")

        for cell in cells:
            cx1, cy1, cx2, cy2 = cell.bbox
            iw = max(0.0, min(lx2, cx2) - max(lx1, cx1))
            ih = max(0.0, min(ly2, cy2) - max(ly1, cy1))
            ioa = (iw * ih) / l_area
            ccx = (cx1 + cx2) * 0.5
            ccy = (cy1 + cy2) * 0.5
            l1 = abs(lcx - ccx) + abs(lcy - ccy)

            if ioa > best_ioa + 1e-6 or (abs(ioa - best_ioa) <= 1e-6 and l1 < best_l1):
                best_ioa = ioa
                best_l1 = l1
                best_cell = cell

        # IoA が正、または中心が表領域内にある場合のみ採用
        in_table = (tx1 - margin <= lcx <= tx2 + margin) and (ty1 - margin <= lcy <= ty2 + margin)
        if best_cell is not None and (best_ioa > 0.05 or in_table):
            best_cell.line_indices.append(idx)
            matched.add(idx)

    # 各セル内の複数行を (y, x) 順で結合
    y_same_tol = max(4.0, baseline_thickness * 0.45)
    for cell in cells:
        if not cell.line_indices:
            cell.text = ""
            cell.has_explicit_break = False
            continue

        # 同一 Y 帯は左→右、異なる Y 帯は上→下へソート
        ordered = _sort_cell_lines_yx(cell.line_indices, lines, y_same_tol)
        cell.line_indices = ordered

        parts: List[str] = []
        has_break = False
        prev_line: Optional[Any] = None

        for l_idx in ordered:
            cur_line = lines[l_idx]
            cur_txt = (getattr(cur_line, "text", "") or "").strip()
            if not cur_txt:
                continue

            if not parts:
                parts.append(cur_txt)
                prev_line = cur_line
                continue

            assert prev_line is not None
            prev_cy = float(prev_line.y) + float(prev_line.height) * 0.5
            cur_cy = float(cur_line.y) + float(cur_line.height) * 0.5
            same_visual_row = abs(cur_cy - prev_cy) <= y_same_tol

            if same_visual_row:
                parts[-1] = join_two_text_segments(parts[-1], cur_txt)
            else:
                prev_txt = parts[-1].strip()
                y_gap = float(cur_line.y) - float(prev_line.y + prev_line.height)
                is_bullet_or_item = bool(
                    getattr(cur_line, "list_marker", "")
                    or _RE_EXPLICIT_ITEM_START.match(cur_txt)
                )
                is_para_break = (
                    bool(prev_txt)
                    and prev_txt[-1] in SENTENCE_END_CHARS
                    and y_gap >= baseline_thickness * 0.35
                )
                if is_bullet_or_item or is_para_break:
                    parts.append(cur_txt)
                    has_break = True
                else:
                    parts[-1] = join_two_text_segments(parts[-1], cur_txt)

            prev_line = cur_line

        cell.text = "\n".join(parts)
        cell.has_explicit_break = has_break

    return matched


def _count_column_boundary_usage(
    cells: Sequence[VisualTableCell], total_cols: int
) -> Dict[int, int]:
    """他行でセル境界として使われている内部列インデックスの使用回数を集計する。"""
    usage: Dict[int, int] = {}
    for c in cells:
        if c.col > 0:
            usage[c.col] = usage.get(c.col, 0) + 1
        end_c = c.col + c.colspan
        if end_c < total_cols:
            usage[end_c] = usage.get(end_c, 0) + 1
    return usage


def _find_cell_split_columns(
    cell: VisualTableCell,
    lines: Sequence[Any],
    page_x_coords: Sequence[float],
    boundary_usage: Dict[int, int],
) -> List[int]:
    """セル内の全 OCR 行を跨がず他行で使用中の内部列境界を返す。"""
    split_cols: List[int] = [cell.col]
    for bc in range(cell.col + 1, cell.col + cell.colspan):
        if boundary_usage.get(bc, 0) == 0:
            continue
        bx = page_x_coords[bc]
        crosses_line = False
        left_count = 0
        right_count = 0
        for idx in cell.line_indices:
            ln = lines[idx]
            lx1 = float(ln.x)
            lx2 = lx1 + max(1.0, float(ln.width))
            if lx1 + 2.0 < bx < lx2 - 2.0:
                crosses_line = True
                break
            if (lx1 + lx2) * 0.5 < bx:
                left_count += 1
            else:
                right_count += 1
        if not crosses_line and left_count >= 1 and right_count >= 1:
            split_cols.append(bc)
    split_cols.append(cell.col + cell.colspan)
    return split_cols


def _rebuild_split_sub_cells(
    cell: VisualTableCell,
    split_cols: Sequence[int],
    lines: Sequence[Any],
    page_x_coords: Sequence[float],
    y_same_tol: float,
) -> List[VisualTableCell]:
    """分割境界リストに従ってセル内 OCR 行をサブセル群へ再分配する。"""
    sub_cells: List[VisualTableCell] = []
    for s_idx in range(len(split_cols) - 1):
        sc0, sc1 = split_cols[s_idx], split_cols[s_idx + 1]
        sub_x1, sub_x2 = page_x_coords[sc0], page_x_coords[sc1]
        sub_indices = [
            idx
            for idx in cell.line_indices
            if sub_x1 - 2.0 <= (float(lines[idx].x) + max(1.0, float(lines[idx].width)) * 0.5) <= sub_x2 + 2.0
        ]
        ordered = _sort_cell_lines_yx(sub_indices, lines, y_same_tol)
        text_val = ""
        for l_idx in ordered:
            t = (getattr(lines[l_idx], "text", "") or "").strip()
            if t:
                text_val = join_two_text_segments(text_val, t) if text_val else t
        sub_cells.append(
            VisualTableCell(
                row=cell.row, col=sc0, rowspan=1, colspan=sc1 - sc0,
                bbox=(sub_x1, cell.bbox[1], sub_x2, cell.bbox[3]),
                text=text_val, is_header=cell.is_header, has_explicit_break=False, line_indices=ordered,
            )
        )
    return sub_cells


def _complete_semi_ruled_row_axes(
    y_coords: List[float],
    h_segs: List[Tuple[float, float, float, float]],
    x_coords: Sequence[float],
    text_boxes_work: Sequence[Tuple[float, float, float, float]],
    baseline_work: float,
) -> Tuple[List[float], List[Tuple[float, float, float, float]]]:
    """
    半有線表（三線表など）でデータ行間の水平罫線が存在しない場合、
    テキスト行の Y 帯境界から仮想水平線を補完する。
    """
    if len(y_coords) < 2 or not text_boxes_work or len(x_coords) < 2:
        return y_coords, h_segs

    y_tol = max(6.0, baseline_work * 0.55)
    min_band_gap = max(10.0, baseline_work * 0.7)
    h_x1 = min((min(s[0], s[2]) for s in h_segs), default=x_coords[0])
    h_x2 = max((max(s[0], s[2]) for s in h_segs), default=x_coords[-1])

    new_ys = list(y_coords)
    new_segs = list(h_segs)
    added = False

    for r in range(len(y_coords) - 1):
        y0, y1 = y_coords[r], y_coords[r + 1]
        in_band = [b for b in text_boxes_work if y0 <= (b[1] + b[3]) * 0.5 <= y1]
        if len(in_band) < 4:
            continue
        # Y 帯へクラスタリング
        sorted_b = sorted(in_band, key=lambda b: (b[1] + b[3]) * 0.5)
        bands: List[List[Tuple[float, float, float, float]]] = []
        for box in sorted_b:
            cy = (box[1] + box[3]) * 0.5
            if not bands or abs(cy - ((bands[-1][0][1] + bands[-1][0][3]) * 0.5)) > y_tol:
                bands.append([box])
            else:
                bands[-1].append(box)
        if len(bands) < 2:
            continue
        # 各帯に複数列が存在し、縦並びデータ行になっている場合のみ仮想水平線を挿入
        if sum(1 for b in bands if len(b) >= 2) < 2:
            continue
        for bi in range(len(bands) - 1):
            prev_bot = max(b[3] for b in bands[bi])
            next_top = min(b[1] for b in bands[bi + 1])
            mid_y = (prev_bot + next_top) * 0.5
            if (mid_y - y0) >= min_band_gap and (y1 - mid_y) >= min_band_gap:
                if not any(abs(mid_y - ey) < min_band_gap * 0.7 for ey in new_ys):
                    new_ys.append(mid_y)
                    new_segs.append((h_x1, mid_y, h_x2, mid_y))
                    added = True

    if added:
        new_ys.sort()
    return new_ys, new_segs


def _split_overmerged_rowspan_cells_by_text(
    cells: List[VisualTableCell],
    lines: Sequence[Any],
    y_coords: Sequence[float],
    roi_int_bbox: Tuple[int, int, int, int],
    scale: float,
    baseline_thickness: float,
) -> List[VisualTableCell]:
    """
    かすれ罫線等で水平壁の被覆率が不足し複数行が 1 セル（rowspan >= 2）へ
    誤結合された場合、各行区間に独立テキスト行が存在すれば行単位に分割復元する。
    """
    if not cells or len(y_coords) < 3:
        return cells

    ry1 = float(roi_int_bbox[1])
    inv_scale = 1.0 / scale
    page_y_coords = [ry1 + yc * inv_scale for yc in y_coords]
    num_rows = len(page_y_coords) - 1

    new_cells: List[VisualTableCell] = []
    for cell in cells:
        if cell.rowspan <= 1 or len(cell.line_indices) < 2:
            new_cells.append(cell)
            continue

        row_buckets: Dict[int, List[int]] = {}
        for idx in cell.line_indices:
            ln = lines[idx]
            cy = float(ln.y) + float(ln.height) * 0.5
            best_r = cell.row
            for rr in range(cell.row, min(num_rows, cell.row + cell.rowspan)):
                if page_y_coords[rr] <= cy <= page_y_coords[rr + 1]:
                    best_r = rr
                    break
            row_buckets.setdefault(best_r, []).append(idx)

        # 結合セル内の複数行区間それぞれにテキスト行が分布している場合のみ誤連結として分割
        if len(row_buckets) < 2:
            new_cells.append(cell)
            continue

        x1, _, x2, _ = cell.bbox
        for rr in range(cell.row, cell.row + cell.rowspan):
            b_indices = row_buckets.get(rr, [])
            b_indices.sort(key=lambda i: (float(lines[i].y), float(lines[i].x)))
            txt = "".join(str(lines[i].text).strip() for i in b_indices if str(lines[i].text).strip())
            ry_top = page_y_coords[rr] if rr < len(page_y_coords) else cell.bbox[1]
            ry_bot = page_y_coords[rr + 1] if (rr + 1) < len(page_y_coords) else cell.bbox[3]
            new_cells.append(
                VisualTableCell(
                    row=rr,
                    col=cell.col,
                    rowspan=1,
                    colspan=cell.colspan,
                    bbox=(x1, ry_top, x2, ry_bot),
                    text=txt,
                    is_header=cell.is_header and rr == cell.row,
                    has_explicit_break=False,
                    line_indices=b_indices,
                )
            )

    new_cells.sort(key=lambda c: (c.row, c.col))
    return new_cells


def _split_overmerged_span_cells_by_text(
    cells: List[VisualTableCell],
    lines: Sequence[Any],
    x_coords: Sequence[float],
    roi_int_bbox: Tuple[int, int, int, int],
    scale: float,
    baseline_thickness: float,
) -> List[VisualTableCell]:
    """
    色帯ヘッダ等で薄い縦罫線が消えて複数列が 1 セル（colspan > 1, rowspan == 1）へ
    誤結合された場合、他行のアクティブ列境界でセルを復元分割する。
    """
    if not cells or len(x_coords) < 3:
        return cells

    rx1 = float(roi_int_bbox[0])
    inv_scale = 1.0 / scale
    page_x_coords = [rx1 + xc * inv_scale for xc in x_coords]
    y_same_tol = max(4.0, baseline_thickness * 0.45)
    boundary_usage = _count_column_boundary_usage(cells, len(x_coords) - 1)

    new_cells: List[VisualTableCell] = []
    for cell in cells:
        if cell.colspan <= 1 or cell.rowspan != 1 or len(cell.line_indices) < 2:
            new_cells.append(cell)
            continue
        cys = [float(lines[i].y) + float(lines[i].height) * 0.5 for i in cell.line_indices]
        if max(cys) - min(cys) > y_same_tol * 2.0:
            new_cells.append(cell)
            continue
        split_cols = _find_cell_split_columns(cell, lines, page_x_coords, boundary_usage)
        if len(split_cols) <= 2:
            new_cells.append(cell)
            continue
        new_cells.extend(_rebuild_split_sub_cells(cell, split_cols, lines, page_x_coords, y_same_tol))

    new_cells.sort(key=lambda c: (c.row, c.col))
    return new_cells


def _merge_dominant_span_row_fragments(
    rows_map: Dict[int, List[VisualTableCell]],
    dominant_spans: Sequence[Tuple[int, int]],
    num_rows: int,
) -> List[VisualTableCell]:
    """支配的な単一セル区間内で細切れになった空セル群を 1 セルへ統合する。"""
    for r in range(num_rows):
        r_cells = rows_map.get(r, [])
        if not r_cells:
            continue
        for c_start, c_end in dominant_spans:
            inside = [c for c in r_cells if c.col >= c_start and (c.col + c.colspan) <= c_end]
            if len(inside) <= 1 or any(c.rowspan != 1 for c in inside):
                continue
            if sum(c.colspan for c in inside) != (c_end - c_start):
                continue
            non_empty = [c for c in inside if c.text.strip()]
            if len(non_empty) > 1:
                continue
            primary = non_empty[0] if non_empty else inside[0]
            merged_cell = VisualTableCell(
                row=r, col=c_start, rowspan=1, colspan=c_end - c_start,
                bbox=(
                    min(c.bbox[0] for c in inside), min(c.bbox[1] for c in inside),
                    max(c.bbox[2] for c in inside), max(c.bbox[3] for c in inside),
                ),
                text=primary.text, is_header=primary.is_header,
                has_explicit_break=primary.has_explicit_break,
                line_indices=list(primary.line_indices),
            )
            inside_ids = {id(c) for c in inside}
            r_cells = [c for c in r_cells if id(c) not in inside_ids]
            r_cells.append(merged_cell)
            r_cells.sort(key=lambda c: c.col)
            rows_map[r] = r_cells
    return [c for r in range(num_rows) for c in rows_map.get(r, [])]


def _compress_unused_column_boundaries(
    cells: List[VisualTableCell], num_cols: int
) -> int:
    """全セルの開始・終了列として未使用の内部列境界を除去し、新 num_cols を返す。"""
    active_boundaries: Set[int] = {0, num_cols}
    for c in cells:
        active_boundaries.add(c.col)
        active_boundaries.add(c.col + c.colspan)
    sorted_bounds = sorted(b for b in active_boundaries if 0 <= b <= num_cols)
    new_num_cols = len(sorted_bounds) - 1
    if 1 <= new_num_cols < num_cols:
        bound_to_idx = {b: i for i, b in enumerate(sorted_bounds)}
        for c in cells:
            new_start = bound_to_idx[c.col]
            new_end = bound_to_idx[c.col + c.colspan]
            c.col = new_start
            c.colspan = max(1, new_end - new_start)
        return new_num_cols
    return num_cols


def _compact_redundant_empty_splits(
    cells: List[VisualTableCell],
    num_rows: int,
    num_cols: int,
) -> Tuple[List[VisualTableCell], int]:
    """
    センタリング余白や偽縦線によって生じた不要な空セル分割を統合し、
    全行で未使用となった冗長な原子列境界を圧縮する。
    """
    if not cells or num_rows < 2 or num_cols < 2:
        return cells, num_cols

    rows_map: Dict[int, List[VisualTableCell]] = {r: [] for r in range(num_rows)}
    for c in cells:
        rows_map.setdefault(c.row, []).append(c)
    for r_list in rows_map.values():
        r_list.sort(key=lambda c: c.col)

    span_row_counts: Dict[Tuple[int, int], int] = {}
    for c in cells:
        if c.colspan >= 2:
            span = (c.col, c.col + c.colspan)
            span_row_counts[span] = span_row_counts.get(span, 0) + c.rowspan

    min_support = max(2, (num_rows + 1) // 2)
    dominant_spans = sorted(
        (span for span, cnt in span_row_counts.items() if cnt >= min_support),
        key=lambda s: (s[1] - s[0]),
        reverse=True,
    )
    if dominant_spans:
        cells = _merge_dominant_span_row_fragments(rows_map, dominant_spans, num_rows)

    num_cols = _compress_unused_column_boundaries(cells, num_cols)
    cells.sort(key=lambda c: (c.row, c.col))
    return cells, num_cols


def _sort_cell_lines_yx(
    indices: Sequence[int],
    lines: Sequence[Any],
    y_same_tol: float,
) -> List[int]:
    """セル内行インデックスを視覚的な (上→下, 左→右) 順へ安定ソートする。"""
    if len(indices) <= 1:
        return list(indices)

    by_y = sorted(indices, key=lambda i: (float(lines[i].y) + float(lines[i].height) * 0.5, float(lines[i].x)))
    bands: List[Tuple[float, List[int]]] = []
    for i in by_y:
        cy = float(lines[i].y) + float(lines[i].height) * 0.5
        if bands and abs(cy - bands[-1][0]) <= y_same_tol:
            bands[-1][1].append(i)
            n = len(bands[-1][1])
            bands[-1] = ((bands[-1][0] * (n - 1) + cy) / n, bands[-1][1])
        else:
            bands.append((cy, [i]))

    ordered: List[int] = []
    for _, grp in bands:
        grp.sort(key=lambda i: float(lines[i].x))
        ordered.extend(grp)
    return ordered


# ---------------------------------------------------------------------------
# 7. ヘッダ行判定と GFM / HTML <table> 自動切替出力
# ---------------------------------------------------------------------------

def _classify_header_rows(
    cells: List[VisualTableCell],
    num_rows: int,
    norm_gray: np.ndarray,
    roi_int_bbox: Tuple[int, int, int, int],
    scale: float,
) -> int:
    """
    先頭から何行を <thead>（ヘッダ行）とするか判定し、各セルの is_header を設定する。
    """
    if num_rows <= 1:
        for c in cells:
            c.is_header = True
        return num_rows

    row0_cells = [c for c in cells if c.row == 0]
    header_rows = 1

    # 1. 行 0 に rowspan > 1 のセルがある場合、その下端行までを多段ヘッダに含める
    if row0_cells:
        max_row0_end = max(c.row + c.rowspan for c in row0_cells)
        header_rows = max(header_rows, max_row0_end)

    # 2. 行 0 に colspan > 1 がある場合、直下の行がサブヘッダ（短いラベル群）なら含める
    if header_rows == 1 and any(c.colspan > 1 for c in row0_cells) and num_rows >= 3:
        row1_cells = [c for c in cells if c.row == 1]
        if row1_cells and all(
            len(c.text.strip()) <= 20 and "。" not in c.text for c in row1_cells if c.text.strip()
        ):
            header_rows = max(header_rows, max(c.row + c.rowspan for c in row1_cells))

    # 3. 背景色帯による多段ヘッダ補助（行 0 と同じ色帯背景が連続する場合）
    if num_rows >= 3 and header_rows < num_rows - 1:
        rx1, ry1, _, _ = roi_int_bbox
        row_bg_luma: List[float] = []
        for r in range(num_rows):
            r_cells = [c for c in cells if c.row == r]
            if not r_cells:
                row_bg_luma.append(255.0)
                continue
            y0 = max(0, int(round((min(c.bbox[1] for c in r_cells) - ry1) * scale)) + 2)
            y1 = min(norm_gray.shape[0], int(round((max(c.bbox[3] for c in r_cells) - ry1) * scale)) - 2)
            if y1 > y0:
                row_bg_luma.append(float(np.percentile(norm_gray[y0:y1, :], 75)))
            else:
                row_bg_luma.append(255.0)

        body_luma = float(np.median(row_bg_luma[header_rows:]))
        if abs(row_bg_luma[0] - body_luma) >= 12.0:
            while header_rows < num_rows - 1 and abs(row_bg_luma[header_rows] - row_bg_luma[0]) <= 6.0:
                header_rows += 1

    # 全行がヘッダにならないよう上限を num_rows - 1 に制限
    header_rows = max(1, min(header_rows, num_rows - 1))

    for c in cells:
        c.is_header = c.row < header_rows

    return header_rows


def _get_page_bgr(page_img_ctx: Any) -> Optional[np.ndarray]:
    """PageImageContext からカラー BGR ndarray を安全に取得する。"""
    if page_img_ctx is None:
        return None
    try:
        bgr = getattr(page_img_ctx, "bgr", None)
        if bgr is not None and isinstance(bgr, np.ndarray) and bgr.ndim == 3:
            return bgr
    except Exception:
        pass
    return None


def _detect_cell_figure_bbox(
    cell_bgr: np.ndarray,
    local_text_boxes: Sequence[Tuple[int, int, int, int]],
    baseline_thickness: float,
) -> Optional[Tuple[int, int, int, int]]:
    """
    セル画像内の OCR テキスト領域を除いた部分から、背景と有意に異なる図版・イラストの
    外接矩形 (x1, y1, x2, y2) を返す。該当しなければ None。
    """
    ch, cw = cell_bgr.shape[:2]
    if ch < 20 or cw < 20:
        return None

    # セル外周（2px 帯）の中央値色を背景色として推定
    border_pixels = np.concatenate(
        [
            cell_bgr[:2, :, :].reshape(-1, 3),
            cell_bgr[-2:, :, :].reshape(-1, 3),
            cell_bgr[:, :2, :].reshape(-1, 3),
            cell_bgr[:, -2:, :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_bgr = np.median(border_pixels, axis=0)
    diff = np.linalg.norm(cell_bgr.astype(np.float32) - bg_bgr.astype(np.float32), axis=2)
    fg_mask = (diff > 28.0).astype(np.uint8) * 255

    # OCR テキスト行の矩形を除外（少し余裕を持たせて文字エッジ残りを抑制）
    for tx1, ty1, tx2, ty2 in local_text_boxes:
        px1 = max(0, tx1 - 2)
        py1 = max(0, ty1 - 2)
        px2 = min(cw, tx2 + 2)
        py2 = min(ch, ty2 + 2)
        if px2 > px1 and py2 > py1:
            fg_mask[py1:py2, px1:px2] = 0

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3))
    fg_mask = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel)

    fg_area = int(np.count_nonzero(fg_mask))
    cell_area = ch * cw
    if fg_area < max(250, int(cell_area * 0.03)):
        return None

    ys, xs = np.where(fg_mask > 0)
    if ys.size == 0 or xs.size == 0:
        return None
    fx1, fx2 = int(xs.min()), int(xs.max()) + 1
    fy1, fy2 = int(ys.min()), int(ys.max()) + 1
    fw, fh = fx2 - fx1, fy2 - fy1

    min_dim = max(20, int(baseline_thickness * 0.9))
    if fw < min_dim or fh < min_dim:
        return None

    # 全面単色塗りつぶしなどの誤検出を除外
    if fw >= cw * 0.95 and fh >= ch * 0.95 and (fg_area / max(1, cell_area)) >= 0.90:
        return None

    margin = 3
    return (
        max(0, fx1 - margin),
        max(0, fy1 - margin),
        min(cw, fx2 + margin),
        min(ch, fy2 + margin),
    )


def _extract_cell_figures(
    cells: Sequence[VisualTableCell],
    lines: Sequence[Any],
    page_img_ctx: Any,
    assets_dir: Optional[str],
    baseline_thickness: float,
    *,
    page_idx: int = 0,
    table_idx: int = 0,
) -> int:
    """
    データセル内に含まれる図版・イラストを切り出して assets_dir へ保存し、
    各セルの image_rel_path / image_alt を設定する。保存枚数を返す。
    """
    if not assets_dir:
        return 0
    page_bgr = _get_page_bgr(page_img_ctx)
    if page_bgr is None:
        return 0

    import os
    from pathlib import Path

    img_h, img_w = page_bgr.shape[:2]
    inset = max(3, int(baseline_thickness * 0.2))
    assets_name = Path(assets_dir).name or "assets"
    saved_count = 0

    for cell in cells:
        if cell.is_header:
            continue
        cx1, cy1, cx2, cy2 = cell.bbox
        rx1 = max(0, int(round(cx1)) + inset)
        ry1 = max(0, int(round(cy1)) + inset)
        rx2 = min(img_w, int(round(cx2)) - inset)
        ry2 = min(img_h, int(round(cy2)) - inset)
        if rx2 - rx1 < 20 or ry2 - ry1 < 20:
            continue

        local_text_boxes: List[Tuple[int, int, int, int]] = []
        for l_idx in cell.line_indices:
            ln = lines[l_idx]
            lx1 = int(round(float(ln.x))) - rx1
            ly1 = int(round(float(ln.y))) - ry1
            lx2 = int(round(float(ln.x + ln.width))) - rx1
            ly2 = int(round(float(ln.y + ln.height))) - ry1
            local_text_boxes.append((lx1, ly1, lx2, ly2))

        cell_bgr = page_bgr[ry1:ry2, rx1:rx2]
        fig_box = _detect_cell_figure_bbox(cell_bgr, local_text_boxes, baseline_thickness)
        if fig_box is None:
            continue

        fx1, fy1, fx2, fy2 = fig_box
        crop_bgr = cell_bgr[fy1:fy2, fx1:fx2]
        if crop_bgr.size == 0:
            continue

        os.makedirs(assets_dir, exist_ok=True)
        fname = f"table_p{page_idx:04d}_t{table_idx:02d}_r{cell.row:02d}_c{cell.col:02d}.png"
        out_path = os.path.join(assets_dir, fname)
        ok, buf = cv2.imencode(".png", crop_bgr)
        if not ok:
            continue
        with open(out_path, "wb") as f:
            f.write(buf.tobytes())

        cell.image_rel_path = f"{assets_name}/{fname}"
        first_txt = cell.text.split("\n")[0].strip() if cell.text else ""
        cell.image_alt = first_txt[:60] if first_txt else "図"
        saved_count += 1

    return saved_count


def render_visual_table_html(
    cells: Sequence[VisualTableCell],
    num_rows: int,
    header_row_count: int,
) -> str:
    """
    CommonMark HTML ブロック＆EPUB 3.0 XHTML5 互換の整形式
    <table><thead>...</thead><tbody>...</tbody></table> を生成する。
    """
    rows_map: Dict[int, List[VisualTableCell]] = {r: [] for r in range(num_rows)}
    for c in cells:
        rows_map.setdefault(c.row, []).append(c)
    for r_cells in rows_map.values():
        r_cells.sort(key=lambda c: c.col)

    def _fmt_cell(c: VisualTableCell) -> str:
        tag = "th" if c.is_header else "td"
        attrs: List[str] = []
        if c.colspan > 1:
            attrs.append(f'colspan="{c.colspan}"')
        if c.rowspan > 1:
            attrs.append(f'rowspan="{c.rowspan}"')
        attr_str = (" " + " ".join(attrs)) if attrs else ""
        parts: List[str] = []
        if c.text:
            parts.extend(html.escape(ln, quote=True) for ln in c.text.split("\n"))
        if c.image_rel_path:
            esc_src = html.escape(c.image_rel_path, quote=True)
            esc_alt = html.escape(c.image_alt or "図", quote=True)
            parts.append(f'<img src="{esc_src}" alt="{esc_alt}"/>')
        inner = "<br/>".join(parts) if parts else ""
        return f"<{tag}{attr_str}>{inner}</{tag}>"

    out: List[str] = ["<table>"]
    head_rows = [r for r in range(min(header_row_count, num_rows)) if rows_map.get(r)]
    body_rows = [r for r in range(header_row_count, num_rows) if rows_map.get(r)]

    if head_rows:
        out.append("  <thead>")
        for r in head_rows:
            out.append("    <tr>" + "".join(_fmt_cell(c) for c in rows_map[r]) + "</tr>")
        out.append("  </thead>")
    if body_rows:
        out.append("  <tbody>")
        for r in body_rows:
            out.append("    <tr>" + "".join(_fmt_cell(c) for c in rows_map[r]) + "</tr>")
        out.append("  </tbody>")
    out.append("</table>")

    html_str = "\n".join(out)
    # 整形式 XML であることを自己検証
    ET.fromstring(html_str)
    return html_str


def _format_visual_table_output(
    cells: Sequence[VisualTableCell],
    num_rows: int,
    num_cols: int,
    header_row_count: int,
) -> Tuple[str, str]:
    """
    GFM / HTML 自動切替ルールに基づきテーブル文字列を生成する。
    - 全セル colspan == 1 and rowspan == 1、単一行ヘッダ、セル内強制改行なし → GFM
    - それ以外 → 整形式 HTML <table>
    """
    is_simple_grid = (
        header_row_count == 1
        and all(
            c.colspan == 1
            and c.rowspan == 1
            and not c.has_explicit_break
            and "\n" not in c.text
            and not c.image_rel_path
            for c in cells
        )
    )

    if is_simple_grid:
        from kkocr.builders.table_renderer_utils import format_markdown_table

        grid = [["" for _ in range(num_cols)] for _ in range(num_rows)]
        for c in cells:
            if 0 <= c.row < num_rows and 0 <= c.col < num_cols:
                grid[c.row][c.col] = c.text
        gfm = format_markdown_table(grid, include_separator=True)
        if gfm:
            return gfm, "gfm"

    return render_visual_table_html(cells, num_rows, header_row_count), "html"


# ---------------------------------------------------------------------------
# 8. 公開エントリポイント
# ---------------------------------------------------------------------------

def _collect_roi_candidate_boxes(
    lines: Sequence[Any],
    candidate_line_indices: Sequence[int],
    roi_int_bbox: Tuple[int, int, int, int],
    work_w: int,
    work_h: int,
    scale: float,
    baseline_thickness: float,
) -> Tuple[List[int], List[Tuple[float, float, float, float]]]:
    """ROI 内の候補 OCR 行インデックスと work 座標系バウンディングボックスを収集する。"""
    rx1, ry1, rx2, ry2 = roi_int_bbox
    roi_margin = max(8.0, baseline_thickness * 0.5)
    roi_indices: List[int] = []
    text_boxes_work: List[Tuple[float, float, float, float]] = []
    for idx in candidate_line_indices:
        line = lines[idx]
        if not (getattr(line, "text", "") or "").strip():
            continue
        lx1, ly1 = float(line.x), float(line.y)
        lx2 = lx1 + max(1.0, float(line.width))
        ly2 = ly1 + max(1.0, float(line.height))
        if lx2 < rx1 - roi_margin or lx1 > rx2 + roi_margin or ly2 < ry1 - roi_margin or ly1 > ry2 + roi_margin:
            continue
        roi_indices.append(idx)
        text_boxes_work.append(
            (
                max(0.0, (lx1 - rx1) * scale),
                max(0.0, (ly1 - ry1) * scale),
                min(float(work_w), (lx2 - rx1) * scale),
                min(float(work_h), (ly2 - ry1) * scale),
            )
        )
    return roi_indices, text_boxes_work


def _build_visual_table_cells(
    merged_rects: Sequence[Tuple[int, int, int, int]],
    y_coords: Sequence[float],
    x_coords: Sequence[float],
    roi_int_bbox: Tuple[int, int, int, int],
    inv_scale: float,
) -> List[VisualTableCell]:
    """結合済みセル矩形リストをページ実座標の VisualTableCell 群へ変換する。"""
    rx1, ry1 = roi_int_bbox[0], roi_int_bbox[1]
    return [
        VisualTableCell(
            row=r,
            col=c,
            rowspan=rs,
            colspan=cs,
            bbox=(
                rx1 + x_coords[c] * inv_scale,
                ry1 + y_coords[r] * inv_scale,
                rx1 + x_coords[c + cs] * inv_scale,
                ry1 + y_coords[r + rs] * inv_scale,
            ),
        )
        for r, c, rs, cs in merged_rects
    ]


def _has_valid_occupied_grid(cells: Sequence[VisualTableCell]) -> bool:
    """非空セルが2行以上かつ2列以上に分布している有効な表か判定する。"""
    non_empty = [c for c in cells if c.text.strip()]
    if len(non_empty) < 2:
        return False
    # 全幅結合セル（colspan=全列）だけの行が2つ並んだ空の表を除外するため、
    # 開始列インデックス自体が2種類以上あることを確認する
    occupied_rows = {r for c in non_empty for r in range(c.row, c.row + c.rowspan)}
    occupied_cols = {col for c in non_empty for col in range(c.col, c.col + c.colspan)}
    distinct_start_cols = {c.col for c in non_empty}
    return len(occupied_rows) >= 2 and len(occupied_cols) >= 2 and len(distinct_start_cols) >= 2


def extract_visual_table_in_roi(
    page_img_ctx: Any,
    roi_bbox: Tuple[float, float, float, float],
    lines: Sequence[Any],
    candidate_line_indices: Sequence[int],
    baseline_thickness: float,
    *,
    max_long_side: int = MAX_ROI_LONG_SIDE_PX,
    wall_threshold: float = WALL_COVERAGE_THRESHOLD,
    assets_dir: Optional[str] = None,
    page_idx: int = 0,
    table_idx: int = 0,
) -> Optional[VisualTableResult]:
    """
    指定された表 ROI と OCR 行群から、OpenCV 罫線・色境界解析による表復元を試行する。
    有効な表構造が復元できた場合は VisualTableResult を返し、失敗・棄却時は None を返す。
    """
    page_gray = _get_page_gray(page_img_ctx)
    if page_gray is None:
        return None
    cropped = _crop_and_scale_roi(page_gray, roi_bbox, max_long_side=max_long_side)
    if cropped is None:
        return None

    work_gray, roi_int_bbox, scale = cropped
    rx1, ry1 = roi_int_bbox[0], roi_int_bbox[1]
    work_h, work_w = work_gray.shape[:2]
    baseline_work = max(6.0, float(baseline_thickness) * scale)
    snap_tol = max(3.0, baseline_work * 0.25)
    join_tol = max(5.0, baseline_work * 0.45)

    roi_candidate_indices, text_boxes_work = _collect_roi_candidate_boxes(
        lines, candidate_line_indices, roi_int_bbox, work_w, work_h, scale, baseline_thickness
    )
    if len(roi_candidate_indices) < 2:
        return None

    norm_gray, _ = _prepare_gray_for_lines(work_gray)
    h_mask, v_mask = _extract_rule_masks(norm_gray, baseline_work)

    raw_h_segs = _extract_segments_from_mask(h_mask, "h", baseline_work)
    raw_v_segs = _filter_spurious_vertical_segments(
        _extract_segments_from_mask(v_mask, "v", baseline_work),
        norm_gray, v_mask, text_boxes_work, baseline_work,
    )
    h_coords, h_segs = _merge_parallel_segments(raw_h_segs, "h", snap_tol, join_tol)
    v_coords, v_segs = _merge_parallel_segments(raw_v_segs, "v", snap_tol, join_tol)

    aux_h_segs = _extract_color_band_horizontal_segments(
        norm_gray, text_boxes_work, baseline_work, h_coords, snap_tol
    )
    if aux_h_segs:
        for ax1, ay, ax2, _ in aux_h_segs:
            iy = max(0, min(work_h - 1, int(round(ay))))
            ix1 = max(0, min(work_w - 1, int(round(ax1))))
            ix2 = max(0, min(work_w - 1, int(round(ax2))))
            h_mask[max(0, iy - 1) : min(work_h, iy + 2), ix1 : ix2 + 1] = 255
        h_coords, h_segs = _merge_parallel_segments(
            list(raw_h_segs) + list(aux_h_segs), "h", snap_tol, join_tol
        )

    y_coords, h_segs, x_coords, v_segs, is_semi_ruled = _complete_grid_axes(
        h_coords, h_segs, v_coords, v_segs, text_boxes_work, work_w, work_h, baseline_work, snap_tol
    )
    if is_semi_ruled:
        y_coords, h_segs = _complete_semi_ruled_row_axes(
            y_coords, h_segs, x_coords, text_boxes_work, baseline_work
        )
    num_rows, num_cols = len(y_coords) - 1, len(x_coords) - 1
    if num_rows < 2 or num_cols < 2 or num_rows > 120 or num_cols > 24:
        return None

    merged_rects, repaired_count = _build_merged_cells_with_non_rect_guard(
        y_coords, x_coords, h_segs, v_segs, h_mask, v_mask, snap_tol, wall_threshold=wall_threshold
    )
    if not merged_rects:
        return None

    inv_scale = 1.0 / scale
    cells = _build_visual_table_cells(merged_rects, y_coords, x_coords, roi_int_bbox, inv_scale)
    table_bbox = (
        rx1 + x_coords[0] * inv_scale,
        ry1 + y_coords[0] * inv_scale,
        rx1 + x_coords[-1] * inv_scale,
        ry1 + y_coords[-1] * inv_scale,
    )

    matched_indices = _assign_lines_to_cells(cells, lines, roi_candidate_indices, table_bbox, baseline_thickness)
    if len(matched_indices) < 2:
        return None

    cells = _split_overmerged_span_cells_by_text(
        cells, lines, x_coords, roi_int_bbox, scale, baseline_thickness
    )
    cells = _split_overmerged_rowspan_cells_by_text(
        cells, lines, y_coords, roi_int_bbox, scale, baseline_thickness
    )
    cells, num_cols = _compact_redundant_empty_splits(cells, num_rows, num_cols)
    if not _has_valid_occupied_grid(cells):
        return None

    header_row_count = _classify_header_rows(cells, num_rows, norm_gray, roi_int_bbox, scale)
    if assets_dir:
        _extract_cell_figures(
            cells,
            lines,
            page_img_ctx,
            assets_dir,
            baseline_thickness,
            page_idx=page_idx,
            table_idx=table_idx,
        )
    table_text, output_format = _format_visual_table_output(cells, num_rows, num_cols, header_row_count)
    if not table_text:
        return None

    return VisualTableResult(
        roi_bbox=table_bbox,
        num_rows=num_rows,
        num_cols=num_cols,
        cells=cells,
        table_text=table_text,
        output_format=output_format,
        matched_line_indices=matched_indices,
        header_row_count=header_row_count,
        used_scale=scale,
        is_semi_ruled=is_semi_ruled,
        repaired_non_rect_count=repaired_count,
    )
