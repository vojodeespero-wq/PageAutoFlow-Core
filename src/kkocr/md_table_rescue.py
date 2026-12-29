"""
PageAutoFlow 三線表・交互縞表 2段階レスキューモジュール

ndlocr-lite (DEIM) が縦罫線のない三線表や交互縞（Zebra striping）表を
`<BLOCK TYPE="表組">` として検出せず、複数列を 1 本の横長 `<LINE>` に結合して
出力するケースを救済する。

Stage R1: 視覚的境界（水平 3 本罫線 または 色帯/交互縞 3 段以上）
          + 3 行以上の `<LINE>`
          + 全行帯を縦貫通する列空白ガター（幅 >= baseline_thickness * 1.4）
          + 結合行の存在（過半数の `<LINE>` が列ガターを跨ぐ）
Stage R2: セル画像のタイトクロップ + 常駐 PARSeq（`process_cascade`）部分再認識
          → セル単位 `StructuredLine` へ置換し、仮想 `XmlLayoutBlock(table)` を追加
"""
from __future__ import annotations

import sys
from dataclasses import dataclass
from typing import Any, Callable, List, Optional, Sequence, Tuple

import cv2
import numpy as np

from kkocr.constants import get_bundle_dir
from kkocr.logger import get_logger
from kkocr.md_layout_types import StructuredLine, XmlLayoutBlock

logger = get_logger("kkocr.md_table_rescue")

# セル画像部分再認識コールバック: (page_bgr, cell_bboxes_xyxy) -> Optional[List[str]]
CellRecognizerFn = Callable[[np.ndarray, Sequence[Tuple[int, int, int, int]]], Optional[List[str]]]


@dataclass
class RescuedTableROI:
    """レスキュー対象として検出された未マーク表候補 ROI。"""

    roi_bbox: Tuple[int, int, int, int]  # (x1, y1, x2, y2)
    matched_line_indices: List[int]
    row_intervals: List[Tuple[int, int]]  # (y1, y2)
    col_intervals: List[Tuple[int, int]]  # (x1, x2)
    kind: str  # "three_line" | "color_band"


def _boxes_overlap_ratio(
    a: Tuple[float, float, float, float],
    b: Tuple[float, float, float, float],
) -> float:
    """矩形 a に対する b との重なり面積比率を返す。"""
    ix1, iy1 = max(a[0], b[0]), max(a[1], b[1])
    ix2, iy2 = min(a[2], b[2]), min(a[3], b[3])
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    area_a = max(1.0, (a[2] - a[0]) * (a[3] - a[1]))
    return inter / area_a


def _extract_horizontal_rule_spans(
    gray: np.ndarray,
    baseline_thickness: float,
) -> List[Tuple[int, int, int]]:
    """
    ページ全体から長い水平罫線スパン (y_center, x1, x2) を抽出する。
    """
    img_h, img_w = gray.shape[:2]
    med_luma = float(np.median(gray))
    work = (255 - gray) if med_luma < 120.0 else gray

    block_size = max(11, min(31, int(round(baseline_thickness * 0.9)) | 1))
    binary = cv2.adaptiveThreshold(
        work, 255, cv2.ADAPTIVE_THRESH_MEAN_C, cv2.THRESH_BINARY_INV, block_size, 8
    )

    min_len = max(120, int(img_w * 0.28))
    h_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (min_len, 1))
    h_mask = cv2.morphologyEx(binary, cv2.MORPH_OPEN, h_kernel)
    close_k = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 1))
    h_mask = cv2.morphologyEx(h_mask, cv2.MORPH_CLOSE, close_k)

    num_labels, _, stats, _ = cv2.connectedComponentsWithStats(h_mask, connectivity=8)
    raw: List[Tuple[int, int, int]] = []
    for lbl in range(1, num_labels):
        x = int(stats[lbl, cv2.CC_STAT_LEFT])
        y = int(stats[lbl, cv2.CC_STAT_TOP])
        w = int(stats[lbl, cv2.CC_STAT_WIDTH])
        h = int(stats[lbl, cv2.CC_STAT_HEIGHT])
        if w >= min_len and h <= max(10, int(baseline_thickness * 0.5)):
            raw.append((y + h // 2, x, x + w))

    # Y 座標が近い水平線スパンをマージ
    raw.sort(key=lambda item: (item[0], item[1]))
    merged: List[Tuple[int, int, int]] = []
    y_tol = max(5, int(round(baseline_thickness * 0.3)))
    for yc, x1, x2 in raw:
        if merged and abs(yc - merged[-1][0]) <= y_tol:
            py, px1, px2 = merged[-1]
            # 水平に近接・重複する場合のみ結合
            if x1 <= px2 + 24 and px1 <= x2 + 24:
                merged[-1] = ((py + yc) // 2, min(px1, x1), max(px2, x2))
                continue
        merged.append((yc, x1, x2))
    return merged


def _find_three_line_candidates(
    gray: np.ndarray,
    baseline_thickness: float,
) -> List[Tuple[Tuple[int, int, int, int], str]]:
    """左右幅が揃った水平罫線 3 本以上からなる三線表候補 ROI を返す。"""
    spans = _extract_horizontal_rule_spans(gray, baseline_thickness)
    if len(spans) < 3:
        return []

    img_h = gray.shape[0]
    used = [False] * len(spans)
    candidates: List[Tuple[Tuple[int, int, int, int], str]] = []
    align_tol = max(24, int(round(baseline_thickness * 1.4)))

    for i in range(len(spans)):
        if used[i]:
            continue
        base_y, base_x1, base_x2 = spans[i]
        group = [(base_y, base_x1, base_x2)]
        used[i] = True
        for j in range(i + 1, len(spans)):
            if used[j]:
                continue
            yj, x1j, x2j = spans[j]
            if abs(x1j - base_x1) <= align_tol and abs(x2j - base_x2) <= align_tol:
                if (yj - group[-1][0]) <= int(img_h * 0.45):
                    group.append((yj, x1j, x2j))
                    used[j] = True
        if len(group) >= 3:
            rx1 = min(g[1] for g in group)
            rx2 = max(g[2] for g in group)
            ry1 = group[0][0]
            ry2 = group[-1][0]
            if (ry2 - ry1) >= int(baseline_thickness * 3.5) and (rx2 - rx1) >= int(baseline_thickness * 8.0):
                candidates.append(((rx1, ry1, rx2, ry2), "three_line"))
    return candidates


def _find_color_band_candidates(
    gray: np.ndarray,
    baseline_thickness: float,
) -> List[Tuple[Tuple[int, int, int, int], str]]:
    """
    縦罫線のない色帯ヘッダ・交互縞（Zebra striping）表候補 ROI を背景輝度プロファイルから検出する。
    """
    img_h, img_w = gray.shape[:2]
    # 各行の 85 パーセンタイル輝度（文字の影響を排除した背景輝度）
    row_bg = np.percentile(gray, 85, axis=1).astype(np.float32)
    page_bg = float(np.median(row_bg))

    # ページ背景より 10 輝度以上暗い行（色帯ヘッダ・交互縞行）を抽出
    diff = np.abs(row_bg - page_bg)
    is_tinted = diff >= 10.0
    if int(np.sum(is_tinted)) < int(baseline_thickness * 2.0):
        return []

    # 連続する色帯区間を抽出
    raw_bands: List[Tuple[int, int]] = []
    min_band_h = max(16, int(round(baseline_thickness * 1.1)))
    start: Optional[int] = None
    for y in range(img_h):
        if is_tinted[y] and start is None:
            start = y
        elif not is_tinted[y] and start is not None:
            if (y - start) >= min_band_h:
                raw_bands.append((start, y))
            start = None
    if start is not None and (img_h - start) >= min_band_h:
        raw_bands.append((start, img_h))

    if len(raw_bands) < 2:
        return []

    # 各色帯の水平有効範囲 (x1, x2) を算出
    def _band_x_span(y1: int, y2: int) -> Optional[Tuple[int, int]]:
        strip_bg = np.percentile(gray[y1:y2, :], 85, axis=0).astype(np.float32)
        mask = np.abs(strip_bg - page_bg) >= 8.0
        xs = np.where(mask)[0]
        if xs.size < int(img_w * 0.28):
            return None
        return int(xs[0]), int(xs[-1])

    band_spans: List[Tuple[int, int, int, int]] = []
    for y1, y2 in raw_bands:
        span = _band_x_span(y1, y2)
        if span is not None:
            band_spans.append((span[0], y1, span[1], y2))

    if len(band_spans) < 2:
        return []

    # 左右端が揃った色帯群を 1 つの表候補へまとめる（間の白い偶数行を含む）
    candidates: List[Tuple[Tuple[int, int, int, int], str]] = []
    align_tol = max(24, int(round(baseline_thickness * 1.4)))
    max_gap_y = max(60, int(round(baseline_thickness * 5.0)))
    used = [False] * len(band_spans)

    for i in range(len(band_spans)):
        if used[i]:
            continue
        gx1, gy1, gx2, gy2 = band_spans[i]
        group = [(gx1, gy1, gx2, gy2)]
        used[i] = True
        for j in range(i + 1, len(band_spans)):
            if used[j]:
                continue
            bx1, by1, bx2, by2 = band_spans[j]
            if (
                abs(bx1 - gx1) <= align_tol
                and abs(bx2 - gx2) <= align_tol
                and (by1 - group[-1][3]) <= max_gap_y
            ):
                group.append((bx1, by1, bx2, by2))
                used[j] = True
        if len(group) >= 2:
            rx1 = min(g[0] for g in group)
            rx2 = max(g[2] for g in group)
            ry1 = group[0][1]
            ry2 = group[-1][3]
            # 交互縞（最後の色帯直下に 1 行分の白行がある場合）は白行分の高さだけ下端を拡張
            last_h = group[-1][3] - group[-1][1]
            white_gap = group[1][1] - group[0][3]
            if white_gap >= int(last_h * 0.5):
                ry2 = min(img_h, ry2 + max(last_h, white_gap) + 8)
            candidates.append(((rx1, ry1, rx2, ry2), "color_band"))

    return candidates


def _binarize_text_ink_in_roi(roi_gray: np.ndarray) -> np.ndarray:
    """色帯・白背景の両方が混在する表 ROI から文字インク画素（1=インク）を安定抽出する。"""
    h, w = roi_gray.shape[:2]
    # 行ごとに背景輝度を推定し、背景から十分に離れている画素を文字インクとみなす
    row_bg = np.percentile(roi_gray, 80, axis=1).astype(np.float32).reshape(-1, 1)
    diff = np.abs(roi_gray.astype(np.float32) - row_bg)
    ink = (diff >= 35.0).astype(np.uint8)

    # 水平罫線（行幅の 40% 以上が連続する行）をインクマスクから除外
    row_ratios = np.mean(ink, axis=1)
    rule_rows = row_ratios >= 0.40
    if np.any(rule_rows):
        ink[rule_rows, :] = 0
        # 罫線の上下 1px も抑制
        for ry in np.where(rule_rows)[0]:
            ink[max(0, ry - 1) : min(h, ry + 2), :] = 0

    # 左右端の外枠罫線を抑止
    if w > 6:
        col_ratios = np.mean(ink, axis=0)
        rule_cols = col_ratios >= 0.55
        ink[:, rule_cols] = 0
    return ink


def _merge_non_cooccurring_columns(
    ink: np.ndarray,
    row_intervals_local: Sequence[Tuple[int, int]],
    col_intervals: List[Tuple[int, int]],
    baseline_thickness: float,
) -> List[Tuple[int, int]]:
    """
    中央揃えヘッダと左揃えデータが横方向にズレたことで 1 列が複数列へ過分割された場合に、
    同一行帯で共起しない（＝別々の行にしか現れない）隣接列同士を統合する。
    """
    if len(col_intervals) <= 2:
        return col_intervals

    # 各 (row, col) にインクがあるかを判定
    min_ink_px = max(4, int(round(baseline_thickness * 0.25)))
    active: List[List[bool]] = []
    for y1, y2 in row_intervals_local:
        y1c = max(0, min(ink.shape[0] - 1, y1))
        y2c = max(y1c + 1, min(ink.shape[0], y2))
        row_flags = [
            int(np.sum(ink[y1c:y2c, c1:c2])) >= min_ink_px
            for c1, c2 in col_intervals
        ]
        active.append(row_flags)

    # 同一行で共起していない隣接列を統合（距離が近いペアから優先）
    max_merge_gap = max(160, int(round(baseline_thickness * 10.0)))
    cols = list(col_intervals)
    changed = True
    while changed and len(cols) > 2:
        changed = False
        best_pair: Optional[Tuple[int, int]] = None
        for i in range(len(cols) - 1):
            gap = cols[i + 1][0] - cols[i][1]
            if gap > max_merge_gap:
                continue
            cooccur = any(active[r][i] and active[r][i + 1] for r in range(len(active)))
            if not cooccur:
                if best_pair is None or gap < best_pair[1]:
                    best_pair = (i, gap)
        if best_pair is not None:
            idx = best_pair[0]
            cols[idx] = (cols[idx][0], cols[idx + 1][1])
            cols.pop(idx + 1)
            for r in range(len(active)):
                active[r][idx] = active[r][idx] or active[r][idx + 1]
                active[r].pop(idx + 1)
            changed = True
    return cols


def _detect_through_column_gutters(
    roi_gray: np.ndarray,
    row_intervals_local: Sequence[Tuple[int, int]],
    baseline_thickness: float,
) -> List[Tuple[int, int]]:
    """
    すべての行帯を縦貫通する空白列ガターを検出し、列 X 区間リスト [(x1, x2), ...] を返す。
    """
    _, w = roi_gray.shape[:2]
    if len(row_intervals_local) < 3:
        return []

    ink = _binarize_text_ink_in_roi(roi_gray)
    # 各行帯のインク X 射影を合算（いずれかの行帯に文字があればその X 列は非空白）
    combined_x = np.zeros(w, dtype=np.int32)
    for y1, y2 in row_intervals_local:
        y1c = max(0, min(roi_gray.shape[0] - 1, y1))
        y2c = max(y1c + 1, min(roi_gray.shape[0], y2))
        combined_x += np.sum(ink[y1c:y2c, :], axis=0, dtype=np.int32)

    active_xs = np.where(combined_x > 0)[0]
    if active_xs.size < 10:
        return []

    x_start = int(active_xs[0])
    x_end = int(active_xs[-1]) + 1
    min_gutter_w = max(24, int(round(baseline_thickness * 1.4)))

    # アクティブ領域内の連続空白区間（列ガター）を抽出
    col_intervals: List[Tuple[int, int]] = []
    cur_col_start = x_start
    gap_start: Optional[int] = None
    for x in range(x_start, x_end):
        if combined_x[x] == 0:
            if gap_start is None:
                gap_start = x
        else:
            if gap_start is not None:
                if (x - gap_start) >= min_gutter_w:
                    col_intervals.append((cur_col_start, gap_start))
                    cur_col_start = x
                gap_start = None
    col_intervals.append((cur_col_start, x_end))

    if len(col_intervals) < 2:
        return []

    # 中央揃えヘッダと左揃えデータで過分割された非共起列を統合
    col_intervals = _merge_non_cooccurring_columns(
        ink, row_intervals_local, col_intervals, baseline_thickness
    )
    if len(col_intervals) < 2:
        return []

    # 各列区間が十分な幅を持つか確認（単一文字やノイズ欠片を列と誤認しない）
    min_col_w = max(12, int(round(baseline_thickness * 0.55)))
    if any((c2 - c1) < min_col_w for c1, c2 in col_intervals):
        return []
    return col_intervals


def _group_row_intervals_from_lines(
    roi_bbox: Tuple[int, int, int, int],
    lines: Sequence[StructuredLine],
    matched_indices: Sequence[int],
) -> List[Tuple[int, int]]:
    """ROI 内 `<LINE>` 群の Y 座標から ROI ローカル行区間リストを構築する。"""
    _, ry1, _, ry2 = roi_bbox
    roi_h = ry2 - ry1
    items = sorted(
        [(lines[i].y - ry1, lines[i].y + lines[i].height - ry1) for i in matched_indices],
        key=lambda item: item[0],
    )
    intervals: List[Tuple[int, int]] = []
    for y1, y2 in items:
        pad_y = max(3, int(round((y2 - y1) * 0.25)))
        cy1 = max(0, y1 - pad_y)
        cy2 = min(roi_h, y2 + pad_y)
        if intervals and cy1 < intervals[-1][1]:
            # 重なり時は中間で分離
            mid = (intervals[-1][1] + cy1) // 2
            intervals[-1] = (intervals[-1][0], max(intervals[-1][0] + 1, mid))
            cy1 = min(cy2 - 1, mid)
        if cy2 > cy1:
            intervals.append((cy1, cy2))
    return intervals


def _tighten_cell_bbox_in_roi(
    ink_roi: np.ndarray,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    pad: int = 5,
) -> Optional[Tuple[int, int, int, int]]:
    """セル矩形内の実際の文字インク境界にタイトフィットした ROI ローカル矩形を返す。"""
    h, w = ink_roi.shape[:2]
    cx1, cy1 = max(0, x1), max(0, y1)
    cx2, cy2 = min(w, x2), min(h, y2)
    if cx2 <= cx1 or cy2 <= cy1:
        return None
    sub = ink_roi[cy1:cy2, cx1:cx2]
    ys, xs = np.where(sub > 0)
    if ys.size == 0 or xs.size == 0:
        return None
    tx1 = max(0, cx1 + int(xs.min()) - pad)
    ty1 = max(0, cy1 + int(ys.min()) - pad)
    tx2 = min(w, cx1 + int(xs.max()) + 1 + pad)
    ty2 = min(h, cy1 + int(ys.max()) + 1 + pad)
    if tx2 <= tx1 or ty2 <= ty1:
        return None
    return (tx1, ty1, tx2, ty2)


def detect_unmarked_semi_or_zebra_table_rois(
    page_gray: np.ndarray,
    parsed_lines: Sequence[StructuredLine],
    baseline_thickness: float,
    existing_table_rects: Sequence[Tuple[float, float, float, float]] = (),
) -> List[RescuedTableROI]:
    """
    4 重ガードを満たす未マーク三線表・交互縞表 ROI を検出して返す。
    """
    if page_gray is None or page_gray.ndim != 2 or len(parsed_lines) < 3:
        return []

    # 交互縞の最終白行を取りこぼさないよう、色帯候補を先に評価する
    raw_cands = _find_color_band_candidates(page_gray, baseline_thickness)
    raw_cands.extend(_find_three_line_candidates(page_gray, baseline_thickness))
    if not raw_cands:
        return []

    rescued: List[RescuedTableROI] = []
    seen_bboxes: List[Tuple[float, float, float, float]] = list(existing_table_rects)

    for roi_bbox, kind in raw_cands:
        rx1, ry1, rx2, ry2 = roi_bbox
        roi_f = (float(rx1), float(ry1), float(rx2), float(ry2))
        if any(_boxes_overlap_ratio(roi_f, eb) >= 0.4 for eb in seen_bboxes):
            continue

        # ガード 2: ROI 内に 3 行以上の横書き <LINE> が含まれること
        matched_indices: List[int] = []
        for idx, ln in enumerate(parsed_lines):
            if (
                ln.is_vertical
                or getattr(ln, "is_visual_region", False)
                or getattr(ln, "table_markdown", "")
                or ln.is_toc_item
                or ln.is_toc_chapter
                or ln.speaker_prefix
                or ln.heading_level == 1
            ):
                continue
            cx = float(ln.x) + float(ln.width) * 0.5
            cy = float(ln.y) + float(ln.height) * 0.5
            if (rx1 - 6) <= cx <= (rx2 + 6) and (ry1 - 4) <= cy <= (ry2 + 4):
                matched_indices.append(idx)

        if len(matched_indices) < 3:
            continue

        row_intervals_local = _group_row_intervals_from_lines(roi_bbox, parsed_lines, matched_indices)
        if len(row_intervals_local) < 3:
            continue

        roi_gray = page_gray[ry1:ry2, rx1:rx2]
        # ガード 3: 全行縦貫通の空白列ガターが 1 本以上（= 2 列以上）存在すること
        col_intervals_local = _detect_through_column_gutters(roi_gray, row_intervals_local, baseline_thickness)
        if len(col_intervals_local) < 2:
            continue

        # ガード 4: 既存 <LINE> の過半数が少なくとも 1 本の列ガターを跨いでいること
        gutter_centers_page = [
            float(rx1) + (col_intervals_local[c][1] + col_intervals_local[c + 1][0]) * 0.5
            for c in range(len(col_intervals_local) - 1)
        ]
        spanning_count = 0
        for idx in matched_indices:
            ln = parsed_lines[idx]
            lx1, lx2 = float(ln.x), float(ln.x + ln.width)
            if any((lx1 + 4.0) < gx < (lx2 - 4.0) for gx in gutter_centers_page):
                spanning_count += 1
        if spanning_count < max(2, int(len(matched_indices) * 0.5 + 0.5)):
            continue

        rescued.append(
            RescuedTableROI(
                roi_bbox=roi_bbox,
                matched_line_indices=matched_indices,
                row_intervals=row_intervals_local,
                col_intervals=col_intervals_local,
                kind=kind,
            )
        )
        seen_bboxes.append(roi_f)

    return rescued


def _default_cached_parseq_recognize(
    page_bgr: np.ndarray,
    cell_bboxes_xyxy: Sequence[Tuple[int, int, int, int]],
) -> Optional[List[str]]:
    """
    ndlocr-lite の常駐キャッシュ済み PARSeq（`process_cascade`）を用いて
    セル画像群を認識する。未ロード・失敗時は None を返して安全にスキップする。
    """
    if not cell_bboxes_xyxy:
        return []
    try:
        ndl_src = (get_bundle_dir() / "ndlocr-lite" / "src").resolve()
        if str(ndl_src) not in sys.path:
            sys.path.insert(0, str(ndl_src))

        from kkocr.ocr_engine import OCREngine
        from ocr import RecogLine, _RECOGNIZER_CACHE, get_recognizer, process_cascade

        # 常駐キャッシュが既にある場合のみ利用し、単体ツール実行時等で未ロードなら余計なロードは避ける
        if not _RECOGNIZER_CACHE:
            return None

        args = OCREngine._build_ocr_args(ndl_src)
        rec30 = get_recognizer(args=args, weights_path=args.rec_weights30)
        rec50 = get_recognizer(args=args, weights_path=args.rec_weights50)
        rec100 = get_recognizer(args=args)

        h, w = page_bgr.shape[:2]
        jobs: List[RecogLine] = []
        for idx, (x1, y1, x2, y2) in enumerate(cell_bboxes_xyxy):
            cx1, cy1 = max(0, x1), max(0, y1)
            cx2, cy2 = min(w, x2), min(h, y2)
            crop = page_bgr[cy1:cy2, cx1:cx2]
            if crop.size == 0:
                crop = np.full((24, 24, 3), 255, dtype=np.uint8)
            jobs.append(RecogLine(npimg=crop, idx=idx, pred_char_cnt=3))

        results = process_cascade(jobs, rec30, rec50, rec100, is_cascade=True)
        if len(results) == len(cell_bboxes_xyxy) and all(isinstance(x, str) for x in results):
            return [x.strip() for x in results]
        out = [""] * len(cell_bboxes_xyxy)
        for item in results:
            if hasattr(item, "idx") and 0 <= item.idx < len(out):
                out[item.idx] = str(getattr(item, "pred_str", "") or "").strip()
        return out
    except Exception as exc:
        logger.debug("表レスキュー PARSeq 部分再認識をスキップ: %s", exc)
        return None


def rescue_merged_line_tables(
    parsed_lines: List[StructuredLine],
    page_img_ctx: Any,
    baseline_thickness: float,
    existing_table_blocks: Optional[Sequence[XmlLayoutBlock]] = None,
    recognizer_fn: Optional[CellRecognizerFn] = None,
) -> Tuple[List[StructuredLine], List[XmlLayoutBlock]]:
    """
    未マークの三線表・交互縞表で結合された横長 `<LINE>` 群をセル単位の
    `StructuredLine` へ分割・部分再認識し、仮想 `XmlLayoutBlock(table)` を追加返却する。
    """
    added_blocks: List[XmlLayoutBlock] = []
    if page_img_ctx is None or len(parsed_lines) < 3:
        return parsed_lines, added_blocks

    page_gray = getattr(page_img_ctx, "gray", None)
    page_bgr = getattr(page_img_ctx, "bgr", None)
    if page_gray is None or page_bgr is None:
        return parsed_lines, added_blocks

    existing_rects = [
        (float(b.x), float(b.y), float(b.x + b.width), float(b.y + b.height))
        for b in (existing_table_blocks or [])
    ]
    rois = detect_unmarked_semi_or_zebra_table_rois(
        page_gray, parsed_lines, baseline_thickness, existing_table_rects=existing_rects
    )
    if not rois:
        return parsed_lines, added_blocks

    rec_fn = recognizer_fn or _default_cached_parseq_recognize
    replace_by_first_idx: dict[int, List[StructuredLine]] = {}
    remove_indices: set[int] = set()

    for roi in rois:
        rx1, ry1, rx2, ry2 = roi.roi_bbox
        roi_gray = page_gray[ry1:ry2, rx1:rx2]
        ink_roi = _binarize_text_ink_in_roi(roi_gray)

        cell_meta: List[Tuple[int, int, Tuple[int, int, int, int]]] = []
        cell_bboxes_page: List[Tuple[int, int, int, int]] = []
        for r_i, (ly1, ly2) in enumerate(roi.row_intervals):
            for c_i, (lx1, lx2) in enumerate(roi.col_intervals):
                tight = _tighten_cell_bbox_in_roi(ink_roi, lx1, ly1, lx2, ly2, pad=5)
                if tight is None:
                    continue
                bx1, by1, bx2, by2 = rx1 + tight[0], ry1 + tight[1], rx1 + tight[2], ry1 + tight[3]
                cell_meta.append((r_i, c_i, (bx1, by1, bx2, by2)))
                cell_bboxes_page.append((bx1, by1, bx2, by2))

        if len(cell_bboxes_page) < 4:
            continue

        texts = rec_fn(page_bgr, cell_bboxes_page)
        if not texts or len(texts) != len(cell_bboxes_page):
            continue

        non_empty = [(meta, txt.strip()) for meta, txt in zip(cell_meta, texts) if txt and txt.strip()]
        if len(non_empty) < 4:
            continue

        # レスキュー成功: 元の結合行をセル単位 StructuredLine 群へ置換
        first_idx = min(roi.matched_line_indices)
        template = parsed_lines[first_idx]
        new_cell_lines: List[StructuredLine] = []
        for seq_i, ((_r_i, _c_i, (bx1, by1, bx2, by2)), txt) in enumerate(non_empty):
            new_cell_lines.append(
                StructuredLine(
                    page_idx=template.page_idx,
                    order=template.order + seq_i,
                    text=txt,
                    line_type="本文",
                    x=bx1,
                    y=by1,
                    width=max(4, bx2 - bx1),
                    height=max(4, by2 - by1),
                    is_vertical=False,
                    first_ink_pos=bx1,
                    textblock_id=-1,
                    conf=0.90,
                    column_id=template.column_id,
                    column_bbox=template.column_bbox,
                )
            )

        replace_by_first_idx[first_idx] = new_cell_lines
        for idx in roi.matched_line_indices:
            if idx != first_idx:
                remove_indices.add(idx)

        pad = 6.0
        added_blocks.append(
            XmlLayoutBlock(
                block_type="表組",
                kind="table",
                x=max(0.0, float(rx1) - pad),
                y=max(0.0, float(ry1) - pad),
                width=float(rx2 - rx1) + pad * 2.0,
                height=float(ry2 - ry1) + pad * 2.0,
                conf=0.85,
            )
        )
        logger.debug(
            "未マーク %s 表をレスキュー: roi=%s, cells=%d, replaced_lines=%d",
            roi.kind,
            roi.roi_bbox,
            len(new_cell_lines),
            len(roi.matched_line_indices),
        )

    if not replace_by_first_idx:
        return parsed_lines, added_blocks

    rebuilt: List[StructuredLine] = []
    for idx, line in enumerate(parsed_lines):
        if idx in remove_indices:
            continue
        if idx in replace_by_first_idx:
            rebuilt.extend(replace_by_first_idx[idx])
        else:
            rebuilt.append(line)

    # order を連番に再採番
    for new_ord, ln in enumerate(rebuilt):
        ln.order = new_ord
    return rebuilt, added_blocks
