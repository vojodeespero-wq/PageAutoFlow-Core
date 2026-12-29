"""
PageAutoFlow - 非テキスト領域の逆算抽出＆QRコードデコードモジュール

OCR 結果（XML）の <TEXTBLOCK> / <LINE> バウンディングボックス群をマスクし、
残った領域から写真・図解・QRコードの位置を推定して切り出し保存する。
QRコード領域はデコードして URL リンクの自動付与に活用する。
"""
from dataclasses import dataclass, field
import os
from pathlib import Path
from typing import List, Optional, Tuple
import xml.etree.ElementTree as ET

import cv2
import numpy as np
from PIL import Image

from kkocr.logger import get_logger
from kkocr.md_layout_utils import (
    PageImageContext,
    PageLayoutBlocks,
    XmlLayoutBlock,
    extract_page_layout_blocks,
    filter_equation_blocks_and_suppressed_lines,
)

logger = get_logger("kkocr.region_extractor")

# Stage 2 のテキストマスクに含める <BLOCK TYPE="..."> 種別
# （数式・化学式・図版・組織図は Stage 1 で抽出するためマスクしない）
_TEXT_MASK_BLOCK_TYPES = frozenset({"表組", "広告", "柱", "ノンブル", "ルビ"})

# Stage 1 NMS 統合時の種別優先度（高い方を優先）
_STAGE1_KIND_PRIORITY = {
    "equation": 3,
    "chemical": 3,
    "chart": 2,
    "figure": 1,
}


@dataclass
class ExtractedVisualRegion:
    """ページ画像から抽出された非テキスト領域（写真・図解・数式・化学式・図表・QRコード等）"""

    page_idx: int  # 1-indexed 物理ページ番号
    x: int
    y: int
    width: int
    height: int
    kind: str = "figure"  # "qr" | "figure" | "equation" | "chemical" | "chart"
    image_path: str = ""
    qr_urls: List[str] = field(default_factory=list)
    caption_hint: str = ""
    column_id: int = 0

    @property
    def center_y(self) -> float:
        return self.y + self.height * 0.5


def decode_qr_from_pil(pil_img: Image.Image) -> List[str]:
    """
    PIL Image から QR コードをデコードし、重複なしの文字列リストを返す。
    小さな QR コードでも認識できるよう、必要に応じて余白付与・拡大リトライを行う。
    """
    rgb = pil_img.convert("RGB")
    bgr = cv2.cvtColor(np.array(rgb), cv2.COLOR_RGB2BGR)
    detector = cv2.QRCodeDetector()

    results: List[str] = []

    def _try_decode(img_arr: np.ndarray) -> None:
        try:
            retval, decoded_info, _, _ = detector.detectAndDecodeMulti(img_arr)
            if retval and decoded_info:
                for txt in decoded_info:
                    s = (txt or "").strip()
                    if s and s not in results:
                        results.append(s)
        except Exception:
            pass
        if not results:
            try:
                data, _, _ = detector.detectAndDecode(img_arr)
                s = (data or "").strip()
                if s and s not in results:
                    results.append(s)
            except Exception:
                pass

    _try_decode(bgr)
    if not results:
        # 2倍拡大＋白余白パディングでリトライ
        h, w = bgr.shape[:2]
        if w > 0 and h > 0:
            scale = 2 if min(w, h) < 260 else 1
            resized = (
                cv2.resize(bgr, (w * scale, h * scale), interpolation=cv2.INTER_CUBIC)
                if scale > 1
                else bgr
            )
            padded = cv2.copyMakeBorder(
                resized, 16, 16, 16, 16, cv2.BORDER_CONSTANT, value=(255, 255, 255)
            )
            _try_decode(padded)

    return results


def _build_text_mask(
    xml_path: Optional[str],
    img_w: int,
    img_h: int,
    pad: int = 6,
    extra_mask_rects: Optional[List[Tuple[float, float, float, float]]] = None,
    xml_root: Optional[ET.Element] = None,
) -> np.ndarray:
    """
    テキスト・除外要素・表領域・Stage 1 抽出済み矩形を白 (255) で塗ったマスクを作成する。
    <BLOCK> は TYPE="表組|広告|柱|ノンブル|ルビ" のみマスクし、
    数式・化学式・図版・組織図ブロックは誤って消去しない。
    ページ全体の大枠コンテナ誤爆を防ぐため、ページ面積の 55% 以上の TEXTBLOCK/BLOCK は除外する。
    """
    mask = np.zeros((img_h, img_w), dtype=np.uint8)

    root = xml_root
    if root is None and xml_path and os.path.isfile(xml_path):
        try:
            tree = ET.parse(xml_path)
            root = tree.getroot()
        except Exception:
            root = None

    page_area = float(img_w * img_h)

    def _fill_rect_coords(x1_f: float, y1_f: float, x2_f: float, y2_f: float, p: int) -> None:
        x1 = max(0, int(x1_f) - p)
        y1 = max(0, int(y1_f) - p)
        x2 = min(img_w, int(x2_f) + p)
        y2 = min(img_h, int(y2_f) + p)
        if x2 > x1 and y2 > y1:
            mask[y1:y2, x1:x2] = 255

    def _fill_rect(elem: ET.Element, max_area_ratio: float) -> None:
        try:
            x = int(float(elem.get("X", 0)))
            y = int(float(elem.get("Y", 0)))
            w = int(float(elem.get("WIDTH", 0)))
            h = int(float(elem.get("HEIGHT", 0)))
        except (TypeError, ValueError):
            return
        if w <= 0 or h <= 0:
            return
        if (w * h) > page_area * max_area_ratio:
            return
        _fill_rect_coords(float(x), float(y), float(x + w), float(y + h), pad)

    if root is not None:
        for tb in root.findall(".//TEXTBLOCK"):
            _fill_rect(tb, max_area_ratio=0.55)
        for blk in root.findall(".//BLOCK"):
            b_type = (blk.get("TYPE") or "").strip()
            if b_type in _TEXT_MASK_BLOCK_TYPES:
                _fill_rect(blk, max_area_ratio=0.55)
        for ln in root.findall(".//LINE"):
            _fill_rect(ln, max_area_ratio=0.80)

    if extra_mask_rects:
        for rx1, ry1, rx2, ry2 in extra_mask_rects:
            if rx2 > rx1 and ry2 > ry1:
                _fill_rect_coords(rx1, ry1, rx2, ry2, pad)

    return mask


def _estimate_border_bg_color(bgr: np.ndarray) -> np.ndarray:
    """画像外周ピクセルの中央値から紙面背景色 (BGR) を推定する"""
    h, w = bgr.shape[:2]
    bw = max(2, min(10, w // 20))
    bh = max(2, min(10, h // 20))
    strips = [
        bgr[:bh, :, :].reshape(-1, 3),
        bgr[h - bh :, :, :].reshape(-1, 3),
        bgr[:, :bw, :].reshape(-1, 3),
        bgr[:, w - bw :, :].reshape(-1, 3),
    ]
    border_pixels = np.vstack(strips)
    return np.median(border_pixels, axis=0).astype(np.uint8)


def _iou(box_a: Tuple[int, int, int, int], box_b: Tuple[int, int, int, int]) -> float:
    ax1, ay1, aw, ah = box_a
    bx1, by1, bw, bh = box_b
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax1 + aw, bx1 + bw)
    iy2 = min(ay1 + ah, by1 + bh)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0
    inter = float((ix2 - ix1) * (iy2 - iy1))
    union = float(aw * ah + bw * bh - inter)
    return inter / union if union > 0 else 0.0


def _bbox_iou_and_containment(
    rect_a: Tuple[float, float, float, float],
    rect_b: Tuple[float, float, float, float],
) -> Tuple[float, float, float]:
    """2つの矩形 (x1, y1, x2, y2) の (IoU, inter/area_a, inter/min(area_a, area_b)) を返す。"""
    ax1, ay1, ax2, ay2 = rect_a
    bx1, by1, bx2, by2 = rect_b
    area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
    area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
    if area_a <= 0.0 or area_b <= 0.0:
        return 0.0, 0.0, 0.0
    ix1 = max(ax1, bx1)
    iy1 = max(ay1, by1)
    ix2 = min(ax2, bx2)
    iy2 = min(ay2, by2)
    if ix2 <= ix1 or iy2 <= iy1:
        return 0.0, 0.0, 0.0
    inter = (ix2 - ix1) * (iy2 - iy1)
    union = area_a + area_b - inter
    iou = inter / union if union > 0.0 else 0.0
    cont_a = inter / area_a
    cont_min = inter / min(area_a, area_b)
    return iou, cont_a, cont_min


def _nms_xml_visual_blocks(blocks: List[XmlLayoutBlock]) -> List[XmlLayoutBlock]:
    """
    Stage 1 用 NMS: XML 明示ブロック群の重複（IoU >= 0.50 または包含率 >= 0.80）を
    優先度 equation/chemical > chart > figure で統合する。
    """
    if len(blocks) <= 1:
        return list(blocks)

    ordered = sorted(
        blocks,
        key=lambda b: (
            -_STAGE1_KIND_PRIORITY.get(b.kind, 0),
            -b.conf,
            -(b.width * b.height),
        ),
    )
    kept: List[XmlLayoutBlock] = []
    for cand in ordered:
        is_dup = False
        for prev in kept:
            iou, _, cont_min = _bbox_iou_and_containment(cand.bbox, prev.bbox)
            if iou >= 0.50 or cont_min >= 0.80:
                # 優先度が高い既存ブロックに式番号ヒントが無く、候補側にあれば引き継ぐ
                if not prev.caption_hint and cand.caption_hint:
                    prev.caption_hint = cand.caption_hint
                is_dup = True
                break
        if not is_dup:
            kept.append(cand)
    return kept


def _tight_crop_equation_bbox(
    bgr: np.ndarray,
    bg_color: np.ndarray,
    x1: int,
    y1: int,
    x2: int,
    y2: int,
    img_w: int,
    img_h: int,
    pad: int = 6,
) -> Tuple[int, int, int, int]:
    """数式・化学式クロップ領域の余白を背景差分射影で均一整形する。"""
    roi = bgr[y1:y2, x1:x2]
    if roi.size == 0:
        return x1, y1, x2, y2
    diff = np.abs(roi.astype(np.int16) - bg_color.reshape(1, 1, 3).astype(np.int16))
    fg = np.max(diff, axis=2) > 22
    ys, xs = np.where(fg)
    if len(xs) == 0 or len(ys) == 0:
        return x1, y1, x2, y2
    tx1 = max(0, x1 + int(xs.min()) - pad)
    ty1 = max(0, y1 + int(ys.min()) - pad)
    tx2 = min(img_w, x1 + int(xs.max()) + 1 + pad)
    ty2 = min(img_h, y1 + int(ys.max()) + 1 + pad)
    if (tx2 - tx1) < 12 or (ty2 - ty1) < 12:
        return x1, y1, x2, y2
    return tx1, ty1, tx2, ty2


def _detect_foreground_candidates(
    bgr: np.ndarray,
    gray: np.ndarray,
    xml_path: Optional[str],
    img_w: int,
    img_h: int,
    extra_mask_rects: Optional[List[Tuple[float, float, float, float]]] = None,
    xml_root: Optional[ET.Element] = None,
) -> List[Tuple[int, int, int, int]]:
    """テキスト領域・表・Stage 1 領域を除いた前景マスクから、残余の図解・QR候補を抽出する。"""
    # 1. 背景色との差分 + エッジで「紙面上の描画物」マスクを作成
    bg_color = _estimate_border_bg_color(bgr)
    diff = np.abs(bgr.astype(np.int16) - bg_color.reshape(1, 1, 3).astype(np.int16))
    max_diff = np.max(diff, axis=2)
    fg_color = (max_diff > 22).astype(np.uint8) * 255

    edges = cv2.Canny(gray, 50, 150)
    fg_mask = cv2.bitwise_or(fg_color, edges)

    # 2. OCR テキスト領域・除外ブロック・表・Stage 1 抽出済み矩形をマスクアウト
    text_mask = _build_text_mask(
        xml_path,
        img_w,
        img_h,
        pad=6,
        extra_mask_rects=extra_mask_rects,
        xml_root=xml_root,
    )
    fg_mask[text_mask == 255] = 0

    # 3. 膨張・クロージングで写真・図解・QRモジュールを連結
    k_sz = max(7, min(21, int(min(img_w, img_h) * 0.014) | 1))
    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (k_sz, k_sz))
    closed = cv2.morphologyEx(fg_mask, cv2.MORPH_CLOSE, kernel)

    num_labels, _, stats, _ = cv2.connectedComponentsWithStats(closed, connectivity=8)

    min_dim = max(36, int(min(img_w, img_h) * 0.045))
    page_area = float(img_w * img_h)

    candidates: List[Tuple[int, int, int, int]] = []
    for lbl in range(1, num_labels):
        rx = int(stats[lbl, cv2.CC_STAT_LEFT])
        ry = int(stats[lbl, cv2.CC_STAT_TOP])
        rw = int(stats[lbl, cv2.CC_STAT_WIDTH])
        rh = int(stats[lbl, cv2.CC_STAT_HEIGHT])
        area = int(stats[lbl, cv2.CC_STAT_AREA])

        if rw < min_dim or rh < min_dim:
            continue
        box_area = float(rw * rh)
        if box_area > page_area * 0.85:
            continue
        aspect = max(rw / float(rh), rh / float(rw))
        if aspect > 10.0:
            continue

        # 実際の描画ピクセル密度が極端に低い空白領域を除外
        fg_density = float(np.count_nonzero(fg_mask[ry : ry + rh, rx : rx + rw])) / box_area
        if fg_density < 0.05 or (area / box_area) < 0.15:
            continue

        candidates.append((rx, ry, rw, rh))

    return candidates


def _detect_global_qr_boxes(
    bgr: np.ndarray,
    img_w: int,
    img_h: int,
) -> List[Tuple[int, int, int, int, str]]:
    """画像全体に対する QR コード検出を行い、テキストマスクに一部掛かった QR を救済する。"""
    detector = cv2.QRCodeDetector()
    qr_global_boxes: List[Tuple[int, int, int, int, str]] = []
    try:
        retval, decoded_info, points, _ = detector.detectAndDecodeMulti(bgr)
        if retval and points is not None:
            for idx_q, pts in enumerate(points):
                txt = (decoded_info[idx_q] if decoded_info and idx_q < len(decoded_info) else "") or ""
                txt = txt.strip()
                if not txt:
                    continue
                xs = pts[:, 0]
                ys = pts[:, 1]
                qx = max(0, int(np.floor(np.min(xs))) - 6)
                qy = max(0, int(np.floor(np.min(ys))) - 6)
                qw = min(img_w - qx, int(np.ceil(np.max(xs))) - qx + 6)
                qh = min(img_h - qy, int(np.ceil(np.max(ys))) - qy + 6)
                if qw >= 24 and qh >= 24:
                    qr_global_boxes.append((qx, qy, qw, qh, txt))
    except Exception as e:
        logger.debug("画像全体 QR コード検出例外: %s", e)
    return qr_global_boxes


def _parse_xml_root(xml_path: Optional[str]) -> Optional[ET.Element]:
    """XML ファイルをパースしてルート要素を返す（失敗時は None）。"""
    if not xml_path or not os.path.isfile(xml_path):
        return None
    try:
        return ET.parse(xml_path).getroot()
    except Exception:
        return None


def _extract_stage1_xml_regions(
    xml_root: Optional[ET.Element],
    layout_blocks: Optional[PageLayoutBlocks],
    pil_rgb: Image.Image,
    bgr: np.ndarray,
    img_w: int,
    img_h: int,
    page_idx: int,
    qr_global_boxes: List[Tuple[int, int, int, int, str]],
    used_qr_texts: set[str],
) -> Tuple[List[ExtractedVisualRegion], List[Tuple[float, float, float, float]]]:
    """
    Stage 1: XML の明示的な非テキストブロック (equation / chemical / chart / figure) を
    優先度付き NMS で統合して切り出し候補を生成する。
    """
    page_elem: Optional[ET.Element] = None
    if xml_root is not None:
        page_elem = (
            xml_root
            if str(xml_root.tag).upper() == "PAGE"
            else xml_root.find(".//PAGE")
        )

    blocks = layout_blocks
    if blocks is None and page_elem is not None:
        blocks = extract_page_layout_blocks(page_elem)
    if blocks is None:
        return [], []

    eq_blocks = blocks.equation_blocks
    if page_elem is not None and eq_blocks:
        eq_blocks, _ = filter_equation_blocks_and_suppressed_lines(
            page_elem, eq_blocks, img_w, img_h
        )

    stage1_candidates: List[XmlLayoutBlock] = list(eq_blocks) + list(blocks.figure_blocks)
    if not stage1_candidates:
        return [], []

    merged_blocks = _nms_xml_visual_blocks(stage1_candidates)
    bg_color = _estimate_border_bg_color(bgr)

    stage1_regions: List[ExtractedVisualRegion] = []
    stage1_rects: List[Tuple[float, float, float, float]] = []

    for blk in merged_blocks:
        pad_c = 8
        cx1 = max(0, int(blk.x1) - pad_c)
        cy1 = max(0, int(blk.y1) - pad_c)
        cx2 = min(img_w, int(blk.x2) + pad_c)
        cy2 = min(img_h, int(blk.y2) + pad_c)
        if cx2 <= cx1 or cy2 <= cy1:
            continue

        if blk.kind in ("equation", "chemical"):
            cx1, cy1, cx2, cy2 = _tight_crop_equation_bbox(
                bgr, bg_color, cx1, cy1, cx2, cy2, img_w, img_h, pad=6
            )

        kind = blk.kind
        qr_texts: List[str] = []
        if kind in ("figure", "chart"):
            crop = pil_rgb.crop((cx1, cy1, cx2, cy2))
            qr_texts = decode_qr_from_pil(crop)
            for qx, qy, qw, qh, qtxt in qr_global_boxes:
                if _iou((cx1, cy1, cx2 - cx1, cy2 - cy1), (qx, qy, qw, qh)) > 0.25 and qtxt not in qr_texts:
                    qr_texts.append(qtxt)
            if qr_texts:
                kind = "qr"
                for qt in qr_texts:
                    used_qr_texts.add(qt)

        stage1_regions.append(
            ExtractedVisualRegion(
                page_idx=page_idx,
                x=cx1,
                y=cy1,
                width=cx2 - cx1,
                height=cy2 - cy1,
                kind=kind,
                qr_urls=qr_texts,
                caption_hint=blk.caption_hint,
            )
        )
        # マスク用には元のブロック座標とクロップ座標の和集合を登録
        stage1_rects.append(
            (min(float(cx1), blk.x1), min(float(cy1), blk.y1), max(float(cx2), blk.x2), max(float(cy2), blk.y2))
        )

    return stage1_regions, stage1_rects


def extract_non_text_regions_from_page(
    xml_path: Optional[str],
    img_path: str,
    page_idx: int,
    assets_dir: Optional[str] = None,
    page_img_ctx: Optional[PageImageContext] = None,
    layout_blocks: Optional[PageLayoutBlocks] = None,
    confirmed_table_rects: Optional[List[Tuple[float, float, float, float]]] = None,
) -> List[ExtractedVisualRegion]:
    """
    1ページ分の画像と OCR XML から、2段階抽出で非テキスト領域を切り出す。
    - Stage 1: XML 明示ブロック (数式・化学式・図版・組織図) を優先抽出し NMS 統合
    - Stage 2: テキスト・除外要素・確定表・Stage 1 領域をマスクした残余領域から図解・QR を抽出
    """
    pil_rgb: Optional[Image.Image] = None
    bgr: Optional[np.ndarray] = None
    gray: Optional[np.ndarray] = None

    if page_img_ctx is not None:
        pil_rgb = page_img_ctx.pil_rgb
        bgr = page_img_ctx.bgr
        gray = page_img_ctx.gray
    else:
        if not img_path or not os.path.isfile(img_path):
            return []
        try:
            with Image.open(img_path) as pil_src:
                pil_rgb = pil_src.convert("RGB")
        except Exception as e:
            logger.warning("非テキスト抽出用の画像読み込みに失敗しました (%s): %s", img_path, e)
            return []
        bgr = cv2.cvtColor(np.array(pil_rgb), cv2.COLOR_RGB2BGR)
        gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)

    if pil_rgb is None or bgr is None or gray is None:
        return []

    img_w, img_h = pil_rgb.size
    if img_w < 64 or img_h < 64:
        return []

    xml_root = _parse_xml_root(xml_path)
    qr_global_boxes = _detect_global_qr_boxes(bgr, img_w, img_h)
    used_qr_texts: set[str] = set()

    # Stage 1: XML 明示ブロック優先抽出
    regions, stage1_rects = _extract_stage1_xml_regions(
        xml_root=xml_root,
        layout_blocks=layout_blocks,
        pil_rgb=pil_rgb,
        bgr=bgr,
        img_w=img_w,
        img_h=img_h,
        page_idx=page_idx,
        qr_global_boxes=qr_global_boxes,
        used_qr_texts=used_qr_texts,
    )

    # Stage 2: 残余領域抽出（Stage 1 抽出済み矩形 + 確定済み表矩形をマスクに追加）
    table_rects = list(confirmed_table_rects or [])
    extra_mask_rects = stage1_rects + table_rects
    candidates = _detect_foreground_candidates(
        bgr,
        gray,
        xml_path,
        img_w,
        img_h,
        extra_mask_rects=extra_mask_rects,
        xml_root=xml_root,
    )

    # 候補領域ごとに Stage 1 / 確定表との重複除外、および QR デコード・種別確定
    for rx, ry, rw, rh in candidates:
        cand_rect = (float(rx), float(ry), float(rx + rw), float(ry + rh))
        is_overlapping_stage1_or_table = False
        for ex_rect in extra_mask_rects:
            iou, cont_cand, _ = _bbox_iou_and_containment(cand_rect, ex_rect)
            if iou >= 0.30 or cont_cand >= 0.50:
                is_overlapping_stage1_or_table = True
                break
        if is_overlapping_stage1_or_table:
            continue

        pad_c = 8
        cx1 = max(0, rx - pad_c)
        cy1 = max(0, ry - pad_c)
        cx2 = min(img_w, rx + rw + pad_c)
        cy2 = min(img_h, ry + rh + pad_c)
        crop = pil_rgb.crop((cx1, cy1, cx2, cy2))

        qr_texts = decode_qr_from_pil(crop)
        # グローバル検出された QR と重なるものも紐づけ
        for qx, qy, qw, qh, qtxt in qr_global_boxes:
            if _iou((rx, ry, rw, rh), (qx, qy, qw, qh)) > 0.25 and qtxt not in qr_texts:
                qr_texts.append(qtxt)

        for qt in qr_texts:
            used_qr_texts.add(qt)

        kind = "qr" if qr_texts else "figure"
        regions.append(
            ExtractedVisualRegion(
                page_idx=page_idx,
                x=cx1,
                y=cy1,
                width=cx2 - cx1,
                height=cy2 - cy1,
                kind=kind,
                qr_urls=qr_texts,
            )
        )

    # グローバルQR検出のうち、既存候補に拾われなかったものを追加
    for qx, qy, qw, qh, qtxt in qr_global_boxes:
        if qtxt in used_qr_texts:
            continue
        regions.append(
            ExtractedVisualRegion(
                page_idx=page_idx,
                x=qx,
                y=qy,
                width=qw,
                height=qh,
                kind="qr",
                qr_urls=[qtxt],
            )
        )

    # 読み順（上から下、左から右）にソート
    regions.sort(key=lambda r: (r.y, r.x))

    # 切り出し画像の保存
    if assets_dir and regions:
        out_dir = Path(assets_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for fig_idx, reg in enumerate(regions, 1):
            crop = pil_rgb.crop((reg.x, reg.y, reg.x + reg.width, reg.y + reg.height))
            fname = f"page_{page_idx:04d}_{reg.kind}_{fig_idx:02d}.png"
            fpath = out_dir / fname
            crop.save(str(fpath), format="PNG")
            reg.image_path = str(fpath)

    return regions
