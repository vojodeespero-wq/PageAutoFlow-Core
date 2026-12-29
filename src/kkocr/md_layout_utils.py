"""
PageAutoFlow Markdown/PDF 共有 XML レイアウト・除外判定・インク解析モジュール

ndlocr-lite の XML (<PAGE>/<BLOCK>/<TEXTBLOCK>/<LINE>) とキャプチャ画像から、
行データモデル (StructuredLine / TocEntry / DocumentContext)、除外ブロック抽出、
柱/ノンブル/OCRゴミ行判定、インク濃度計測、見開き論理順並び替えを提供する。
"""
import difflib
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple

import numpy as np
from PIL import Image

from kkocr.md_layout_types import StructuredLine, XmlLayoutBlock
from kkocr.md_text_utils import (
    NON_SPEAKER_WORDS,
    RE_CHAPTER_HEADING,
    RE_TOC_EXPLICIT,
    _clean_border_artifact_text,
    _is_non_heading_noise,
    _normalize_cjk_spacing,
    is_cjk_char,
)


@dataclass
class PageLayoutBlocks:
    """1ページ分の XML <BLOCK> 分類結果と <LINE> -> textblock_id マッピング"""
    strict_exclusion_rects: List[Tuple[float, float, float, float]] = field(default_factory=list)
    header_exclusion_rects: List[Tuple[float, float, float, float]] = field(default_factory=list)
    table_blocks: List[XmlLayoutBlock] = field(default_factory=list)
    equation_blocks: List[XmlLayoutBlock] = field(default_factory=list)
    figure_blocks: List[XmlLayoutBlock] = field(default_factory=list)
    line_to_tb: Dict[int, int] = field(default_factory=dict)


class PageImageContext:
    """
    1ページ分の画像を PIL で1回だけ読み込み、ink_map / bgr / gray を遅延生成キャッシュするコンテキスト。
    ページ処理完了時に close() で画像リソースとキャッシュ配列を解放する。
    """

    def __init__(
        self,
        image_path: Optional[str] = None,
        pil_image: Optional[Image.Image] = None,
    ) -> None:
        self.image_path: Optional[str] = image_path
        self._pil_rgb: Optional[Image.Image] = None
        self._owns_pil: bool = False
        self._ink_map: Optional[np.ndarray] = None
        self._bgr: Optional[np.ndarray] = None
        self._gray: Optional[np.ndarray] = None
        self._load_attempted: bool = False

        if pil_image is not None:
            self._pil_rgb = pil_image.convert("RGB")
            self._owns_pil = True
            self._load_attempted = True

    def _ensure_pil(self) -> Optional[Image.Image]:
        if self._pil_rgb is not None:
            return self._pil_rgb
        if self._load_attempted or not self.image_path:
            return None
        self._load_attempted = True
        try:
            with Image.open(self.image_path) as src:
                self._pil_rgb = src.convert("RGB")
                self._owns_pil = True
        except Exception:
            self._pil_rgb = None
        return self._pil_rgb

    @property
    def pil_rgb(self) -> Optional[Image.Image]:
        """RGB 変換済み PIL Image を返す（読込不可時は None）。"""
        return self._ensure_pil()

    @property
    def size(self) -> Tuple[int, int]:
        """画像サイズ (width, height) を返す（読込不可時は (0, 0)）。"""
        img = self._ensure_pil()
        return img.size if img is not None else (0, 0)

    @property
    def ink_map(self) -> Optional[np.ndarray]:
        """文字ストローク濃度マップを遅延生成してキャッシュ返却する。"""
        if self._ink_map is None:
            img = self._ensure_pil()
            if img is not None:
                self._ink_map = compute_ink_map(img)
        return self._ink_map

    @property
    def bgr(self) -> Optional[np.ndarray]:
        """OpenCV 用 BGR 配列を遅延生成してキャッシュ返却する。"""
        if self._bgr is None:
            img = self._ensure_pil()
            if img is not None:
                import cv2

                self._bgr = cv2.cvtColor(np.asarray(img), cv2.COLOR_RGB2BGR)
        return self._bgr

    @property
    def gray(self) -> Optional[np.ndarray]:
        """OpenCV 用グレースケール配列を遅延生成してキャッシュ返却する。"""
        if self._gray is None:
            bgr = self.bgr
            if bgr is not None:
                import cv2

                self._gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
        return self._gray

    def close(self) -> None:
        """保持している PIL Image および NumPy キャッシュを解放する。"""
        if self._pil_rgb is not None and self._owns_pil:
            try:
                self._pil_rgb.close()
            except Exception:
                pass
        self._pil_rgb = None
        self._ink_map = None
        self._bgr = None
        self._gray = None

    def __enter__(self) -> "PageImageContext":
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.close()


@dataclass
class TocEntry:
    """目次から抽出された見出しエントリ"""
    title: str
    norm_title: str
    level: int  # 1: 章 (H1), 2: 節 (H2)
    page_idx: int = 0
    line_ref: Optional[StructuredLine] = None


@dataclass
class DocumentContext:
    """Pass 1 で構築する文書全体の大域コンテキスト"""
    doc_baseline_thickness: float = 26.0
    doc_baseline_ink: float = 0.16
    is_mostly_vertical: bool = True
    running_headers: Set[str] = field(default_factory=set)
    verified_speakers: Set[str] = field(default_factory=set)
    toc_pages: Set[int] = field(default_factory=set)
    toc_entries: List[TocEntry] = field(default_factory=list)
    has_toc: bool = False


def normalize_for_match(text: str) -> str:
    """見出し照合・重複判定用に空白・記号・括弧を除去して正規化する"""
    if not text:
        return ""
    s = re.sub(
        r"[\s　…‥・\.．,，、。/／\-―─—ー:：;；!！?？「」『』（）()【】\[\]〔〕\"'”’〝〞●○◎★☆◆◇■□→⇒]",
        "",
        text,
    )
    # 全角英数字を半角に揃える
    res = []
    for ch in s:
        cp = ord(ch)
        if 0xFF10 <= cp <= 0xFF5A:
            res.append(chr(cp - 0xFEE0))
        else:
            res.append(ch)
    return "".join(res).lower()


def normalize_for_toc_compare(text: str) -> str:
    """目次辞書と本編見出しのファジー照合用に、同義表記（珈琲⇔コーヒー等）や装飾タグを吸収して正規化する"""
    s = re.sub(r"^\[?(?:column|コラム)\]?\s*", "", text.strip(), flags=re.IGNORECASE)
    norm = normalize_for_match(s)
    norm = norm.replace("珈琲", "コーヒー")
    return norm


def compute_ink_map(img: Image.Image) -> np.ndarray:
    """
    画像から文字ストローク濃度マップ (0.0〜1.0) を計算する。
    緑色ガイド枠 (#00FF66) が周囲に映り込んでいる場合はマスク除外する。
    """
    rgb = np.asarray(img.convert("RGB"), dtype=np.float32)
    r, g, b = rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2]

    # 緑枠線 (#00FF66 付近: Gが高く R, Bが低い) のピクセルを検知
    is_green_border = (g > 180.0) & (r < 80.0) & (b < 140.0)

    gray = 0.299 * r + 0.587 * g + 0.114 * b
    bg_val = float(np.percentile(gray, 85))
    if bg_val < 128.0:
        # ダークモード（黒背景に白文字）の場合
        bg_dark = float(np.percentile(gray, 15))
        ink = np.clip((gray - bg_dark) / max(255.0 - bg_dark, 1.0), 0.0, 1.0)
    else:
        # 通常モード（白・クリーム背景に黒文字）
        ink = np.clip((bg_val - gray) / max(bg_val, 1.0), 0.0, 1.0)

    # 枠線ノイズおよび薄い背景ムラをゼロにする
    ink[is_green_border] = 0.0
    ink = np.where(ink > 0.22, ink, 0.0)
    # 外周 4px の枠線領域も安全のためクリア
    h, w = ink.shape
    if h > 12 and w > 12:
        ink[:4, :] = 0.0
        ink[-4:, :] = 0.0
        ink[:, :4] = 0.0
        ink[:, -4:] = 0.0

    return ink


def measure_line_ink(
    ink_map: Optional[np.ndarray],
    x: int,
    y: int,
    w: int,
    h: int,
    is_vertical: bool,
) -> Tuple[int, float]:
    """インク濃度マップから行の最初の文字開始位置と平均濃度を計測する。"""
    first_ink_pos = y if is_vertical else x
    mean_ink = 0.16
    if ink_map is None:
        return first_ink_pos, mean_ink

    ih, iw = ink_map.shape
    x1, y1 = max(0, x), max(0, y)
    x2, y2 = min(iw, x + w), min(ih, y + h)
    if x2 <= x1 or y2 <= y1:
        return first_ink_pos, mean_ink

    crop = ink_map[y1:y2, x1:x2]
    axis = 1 if is_vertical else 0
    prof = np.mean(crop, axis=axis)
    non_empty = np.where(prof >= 0.015)[0]
    if len(non_empty) > 0:
        first_ink_pos = (y1 if is_vertical else x1) + int(non_empty[0])
        active_crop = (
            crop[non_empty[0] : non_empty[-1] + 1, :]
            if is_vertical
            else crop[:, non_empty[0] : non_empty[-1] + 1]
        )
        mean_ink = float(np.mean(active_crop)) if active_crop.size > 0 else 0.0
    return first_ink_pos, mean_ink


def detect_speaker_or_bold_prefix(
    text: str,
    ink_slice: np.ndarray,
    line_pos: int,
    line_len: int,
    line_thickness: int,
    baseline_ink: float,
    is_vertical: bool = True,
    verified_speakers: Optional[Set[str]] = None,
) -> Tuple[str, str]:
    """
    行頭（縦書きは上部、横書きは左部）に「太字の話者名・キーワード ＋ 1文字空白ギャップ ＋ 本文」があるかを検出し、
    (speaker_prefix, remaining_text) を返す。
    Pass 1 で学習された verified_speakers がある場合は、正確な話者文字数での分割と減衰印字の救済を行う。
    """
    if not text or len(text) < 3:
        return "", text

    # 0. 既に学習済みの話者辞書（verified_speakers）との前方一致チェック
    matched_known_spk = ""
    if verified_speakers:
        # 長い話者名から優先マッチ
        for spk in sorted(verified_speakers, key=len, reverse=True):
            if text.startswith(spk) and len(text) > len(spk) + 1:
                matched_known_spk = spk
                break

    # テキスト自体に明示的な空白区切りがある場合（例: "望月　自民党内の..."）
    m_space = re.match(r"^([^\s　、。「『（()）]{1,6})[\s　]+(.+)$", text)
    if m_space and matched_known_spk and m_space.group(1) == matched_known_spk:
        return matched_known_spk, m_space.group(2).lstrip()

    if ink_slice is None or ink_slice.size == 0:
        return "", text

    # 縦書き時は axis=1 (Y方向プロファイル)、横書き時は axis=0 (X方向プロファイル)
    prof = np.mean(ink_slice, axis=1 if is_vertical else 0)
    is_empty = prof < 0.015

    non_empty_idx = np.where(~is_empty)[0]
    if len(non_empty_idx) == 0:
        return "", text

    first_rel_pos = int(non_empty_idx[0])
    # 行頭から大きく字下げされている場合は話者見出しではない
    if line_pos + first_rel_pos > max(38, int(line_thickness * 1.65)):
        return "", text

    # 行頭から 1〜5.8 文字分の範囲で空白ギャップを探す
    search_end = min(len(is_empty), first_rel_pos + int(line_thickness * 5.8))
    cur_start = None
    best_gap: Optional[Tuple[int, int, float, float]] = None
    min_gap_px = max(14 if matched_known_spk else 18, int(line_thickness * (0.60 if matched_known_spk else 0.75)))

    for pos in range(first_rel_pos + int(line_thickness * 0.75), search_end):
        if is_empty[pos]:
            if cur_start is None:
                cur_start = pos
        else:
            if cur_start is not None:
                gap_len = pos - cur_start
                if gap_len >= min_gap_px:
                    if is_vertical:
                        prefix_ink = float(np.mean(ink_slice[first_rel_pos:cur_start, :]))
                        body_end = min(ink_slice.shape[0], pos + 300)
                        body_ink = float(np.mean(ink_slice[pos:body_end, :])) if body_end > pos + 20 else baseline_ink
                    else:
                        prefix_ink = float(np.mean(ink_slice[:, first_rel_pos:cur_start]))
                        body_end = min(ink_slice.shape[1], pos + 300)
                        body_ink = float(np.mean(ink_slice[:, pos:body_end])) if body_end > pos + 20 else baseline_ink
                    best_gap = (cur_start, pos, prefix_ink, max(body_ink, 0.08))
                    break
            cur_start = None

    if best_gap is None:
        return "", text

    cur_start, _gap_end, prefix_ink, body_ink = best_gap

    # 既知の話者名と一致している場合はインク閾値を緩和（印字かすれ救済）、未知の場合は厳格判定
    if matched_known_spk:
        if prefix_ink < max(body_ink * 1.25, 0.22):
            return "", text
        rest_str = text[len(matched_known_spk):].lstrip()
        if rest_str:
            return matched_known_spk, rest_str

    if prefix_ink < max(body_ink * 1.65, 0.30):
        return "", text

    if m_space:
        cand = m_space.group(1)
        if cand not in NON_SPEAKER_WORDS:
            return cand, m_space.group(2).lstrip()

    # プレフィックス長 (px) から文字数を推定 (1文字あたり約 line_thickness * 1.08 px)
    prefix_px = cur_start - first_rel_pos
    est_chars = max(1, min(6, int(round(prefix_px / max(line_thickness * 1.08, 18.0)))))

    prefix_str = text[:est_chars].strip()
    rest_str = text[est_chars:].lstrip()

    # 一般的な接続詞や記号が含まれる場合は誤検出防止のため棄却
    if (
        not prefix_str
        or not rest_str
        or prefix_str in NON_SPEAKER_WORDS
        or any(ch in prefix_str for ch in "、。「」『』（）()！？!?…")
    ):
        return "", text

    return prefix_str, rest_str


def is_valid_toc_leader_line(text: str) -> bool:
    """
    行テキストが「目次項目＋点線リーダー/ダッシュ＋ページ番号（または誘導矢印）」の形式を持っているか判定する。
    単なる「..」「...」「--」などの記号のみの行は除外する。
    """
    s = text.strip()
    if len(s) < 3:
        return False
    meaningful_chars = [ch for ch in s if is_cjk_char(ch) or ch.isalpha()]
    if len(meaningful_chars) < 2:
        return False

    # 1. 意味文字の後に点線リーダー（……、・・・、.. 等）＋数字が存在する
    if re.search(r"[^\s…‥・\.．]{2,}[\s　]*(?:[…‥]+|[・\.．]{2,})\s*[0-9０-９]{1,4}(?:\s|$|[^\s0-9])", s):
        return True
    # 2. 末尾がハイフン/ダッシュ＋ページ番号（例: "まずは珈琲の味を理解しましょう!-12", "水の硬度...--16"）
    if re.search(r"[ぁ-んァ-ヶ一-龠a-zA-Z!！?？]\s*(?:\-\-|―|─|—|\-)\s*[0-9０-９]{1,3}$", s):
        return True
    # 3. 末尾が目次誘導矢印（例: "最高の一杯を淹れる極意→"）
    if re.search(r"[ぁ-んァ-ヶ一-龠a-zA-Z!！?？]\s*[→⇒]$", s):
        return True
    return False


def is_raw_page_likely_toc(page_elem: ET.Element) -> bool:
    """
    XML の生 <PAGE> 要素から、ブロック除外を行う前に「このページが目次ページである可能性が高いか」を判定する。
    ndlocr-lite が目次領域を <BLOCK TYPE="広告"> や <LINE TYPE="広告文字">、<BLOCK TYPE="柱"> と誤分類しても
    目次項目が消失しないように保護するために使用する。
    """
    raw_lines = page_elem.findall(".//LINE")
    if not raw_lines:
        return False

    has_explicit_toc = False
    leader_cnt = 0
    chapter_cnt = 0
    period_cnt = 0
    leading_num_cnt = 0

    for l_elem in raw_lines:
        t = (l_elem.get("STRING") or "").strip()
        if not t:
            continue
        if RE_TOC_EXPLICIT.match(t) or ("目次" in t and len(t) <= 28) or ("毛くじ" in t and len(t) <= 10):
            has_explicit_toc = True
        if is_valid_toc_leader_line(t):
            leader_cnt += 1
        if RE_CHAPTER_HEADING.match(t):
            chapter_cnt += 1
        if re.match(r"^[0-9０-９]{2}\s*[^\s0-9０-９]", t):
            leading_num_cnt += 1
        if len(t) >= 10 and "。" in t:
            period_cnt += 1

    if has_explicit_toc and (leader_cnt >= 1 or chapter_cnt >= 1 or leading_num_cnt >= 3 or period_cnt <= 2):
        return True
    if leader_cnt >= 3 and period_cnt <= 3:
        return True
    if chapter_cnt >= 3 and period_cnt <= 2:
        return True
    if leading_num_cnt >= 5 and period_cnt <= 3:
        return True
    return False


# 数式ブロックの誤爆ガード・式番号吸収用パターン
_RE_KANA_CHARS = re.compile(r"[\u3041-\u3096\u30A1-\u30F6]")
_RE_MATH_SYMBOLS = re.compile(
    r"[=+−×÷±≠≤≥≈∑∫√∂∞∈∀∃→⇒⇔\^_/<>≪≫∝∴∵∏∮∇∆α-ωΑ-Ω]"
)
_RE_EQUATION_NUMBER = re.compile(
    r"^\s*[\(\[（【]?\d+(?:[.\-－]\d+)*[\)\]）】]?\s*$"
)


def _is_line_overlapping_rect(
    x: float,
    y: float,
    w: float,
    h: float,
    rect: Tuple[float, float, float, float],
    min_overlap_ratio: float = 0.50,
) -> bool:
    """行矩形が対象矩形と中心一致または被覆率 >= min_overlap_ratio で重なるか判定する。"""
    if w <= 0 or h <= 0:
        return False
    rx1, ry1, rx2, ry2 = rect
    cx = x + w * 0.5
    cy = y + h * 0.5
    if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
        return True
    ix1, iy1 = max(x, rx1), max(y, ry1)
    ix2, iy2 = min(x + w, rx2), min(y + h, ry2)
    if ix2 > ix1 and iy2 > iy1:
        inter = (ix2 - ix1) * (iy2 - iy1)
        if inter / float(w * h) >= min_overlap_ratio:
            return True
    return False


def _is_japanese_prose_for_equation_guard(
    texts: List[str], confs: List[float]
) -> bool:
    """
    DEIM の数式ブロック誤爆ガード:
    ブロック内 <LINE> 群が高信頼度 (conf >= 0.80) かつ日本語散文
    （かな比率 >= 0.25・句読点あり・数式記号なし）であるかを判定する。
    """
    if not texts or not confs:
        return False
    if min(confs) < 0.80:
        return False
    joined = "".join(t.strip() for t in texts if t.strip())
    compact = re.sub(r"\s+", "", joined)
    if len(compact) < 4:
        return False
    if _RE_MATH_SYMBOLS.search(compact):
        return False
    if not any(p in compact for p in ("。", "、", "．", "，")):
        return False
    kana_cnt = len(_RE_KANA_CHARS.findall(compact))
    return (kana_cnt / float(len(compact))) >= 0.25


def filter_equation_blocks_and_suppressed_lines(
    page_elem: ET.Element,
    equation_blocks: List[XmlLayoutBlock],
    page_w: int,
    page_h: int,
) -> Tuple[List[XmlLayoutBlock], Set[int]]:
    """
    数式・化学式ブロック (block_eqn / block_cfm) に対し、
    1. 日本語散文誤爆ガード（該当ブロックを棄却してテキスト維持）
    2. 有効数式ブロック上の二重検出・文字化け <LINE> の抑止対象化
    3. 同一 Y 帯右端の孤立式番号 <LINE> の吸収（caption_hint 付与 & 本文抑止）
    を行い、(有効な数式ブロック一覧, 抑止対象 id(line_elem) 集合) を返す。
    """
    if not equation_blocks:
        return [], set()

    raw_lines = page_elem.findall(".//LINE")
    line_infos: List[Tuple[ET.Element, str, float, float, float, float, float]] = []
    for l_elem in raw_lines:
        raw_str = (l_elem.get("STRING") or "").strip()
        if not raw_str:
            continue
        try:
            lx = float(l_elem.get("X", 0))
            ly = float(l_elem.get("Y", 0))
            lw = float(l_elem.get("WIDTH", 0))
            lh = float(l_elem.get("HEIGHT", 0))
        except (TypeError, ValueError):
            continue
        if lw <= 0 or lh <= 0:
            continue
        try:
            conf = float(l_elem.get("CONF", 1.0))
        except (TypeError, ValueError):
            conf = 1.0
        line_infos.append((l_elem, raw_str, lx, ly, lw, lh, conf))

    valid_blocks: List[XmlLayoutBlock] = []
    suppressed_line_ids: Set[int] = set()

    # 1. 各数式ブロックに対し、重なる <LINE> を集めて誤爆ガード＆抑止判定
    for blk in equation_blocks:
        overlapping: List[Tuple[ET.Element, str, float]] = []
        blk_bbox = blk.bbox
        for l_elem, raw_str, lx, ly, lw, lh, conf in line_infos:
            if _is_line_overlapping_rect(lx, ly, lw, lh, blk_bbox, min_overlap_ratio=0.50):
                overlapping.append((l_elem, raw_str, conf))

        if overlapping and _is_japanese_prose_for_equation_guard(
            [item[1] for item in overlapping],
            [item[2] for item in overlapping],
        ):
            # 日本語散文への誤爆と判定し、数式ブロックを棄却して本文テキストを維持する
            continue

        cloned_blk = XmlLayoutBlock(
            block_type=blk.block_type,
            kind=blk.kind,
            x=blk.x,
            y=blk.y,
            width=blk.width,
            height=blk.height,
            conf=blk.conf,
            caption_hint=blk.caption_hint,
        )
        valid_blocks.append(cloned_blk)
        for l_elem, _, _ in overlapping:
            suppressed_line_ids.add(id(l_elem))

    # 2. 有効な数式ブロックと同一 Y 帯の右端余白にある孤立式番号を吸収する
    for blk in valid_blocks:
        eq_cy = blk.y + blk.height * 0.5
        best_cand: Optional[Tuple[float, ET.Element, str]] = None
        for l_elem, raw_str, lx, ly, lw, lh, _conf in line_infos:
            if id(l_elem) in suppressed_line_ids:
                continue
            if len(raw_str) > 12 or not _RE_EQUATION_NUMBER.match(raw_str):
                continue
            l_cy = ly + lh * 0.5
            y_tol = max(blk.height * 0.60, lh * 1.2, 20.0)
            if abs(l_cy - eq_cy) > y_tol:
                continue
            # 数式ブロックの右側にある孤立番号のみ対象
            if lx < blk.x2 - 8.0:
                continue
            if page_w > 0 and (lx - blk.x2) > max(page_w * 0.55, 220.0):
                continue
            dist_score = abs(l_cy - eq_cy) + max(0.0, lx - blk.x2) * 0.05
            if best_cand is None or dist_score < best_cand[0]:
                best_cand = (dist_score, l_elem, raw_str.strip())

        if best_cand is not None:
            _, num_elem, num_text = best_cand
            suppressed_line_ids.add(id(num_elem))
            if not blk.caption_hint:
                blk.caption_hint = num_text

    return valid_blocks, suppressed_line_ids


def is_line_suppressed_by_equation_for_pdf(
    x: float,
    y: float,
    w: float,
    h: float,
    conf: float,
    valid_equation_blocks: List[XmlLayoutBlock],
    high_conf_threshold: float = 0.80,
) -> bool:
    """
    サーチャブルPDF / 固定レイアウトEPUB の透明テキスト層向け数式抑止判定。
    有効な数式ブロック上の低信頼度（文字化け）行のみを抑止し、高信頼度の単純式は検索性維持のため残す。
    """
    if not valid_equation_blocks or conf >= high_conf_threshold:
        return False
    for blk in valid_equation_blocks:
        if _is_line_overlapping_rect(x, y, w, h, blk.bbox, min_overlap_ratio=0.50):
            return True
    return False


def _parse_block_geom(block_elem: ET.Element) -> Tuple[float, float, float, float, float]:
    """XML の BLOCK 要素から座標・サイズ・信頼度を安全にパースする。"""
    try:
        bx = float(block_elem.get("X", 0))
        by = float(block_elem.get("Y", 0))
        bw = float(block_elem.get("WIDTH", 0))
        bh = float(block_elem.get("HEIGHT", 0))
    except (TypeError, ValueError):
        bx = by = bw = bh = 0.0
    try:
        b_conf = float(block_elem.get("CONF", 1.0))
    except (TypeError, ValueError):
        b_conf = 1.0
    return bx, by, bw, bh, b_conf


def _collect_line_to_tb_mapping(
    page_elem: ET.Element,
    strict_block_types: Tuple[str, ...],
    is_toc_candidate: bool,
    line_to_tb: Dict[int, int],
) -> None:
    """PAGE 直下の TEXTBLOCK / BLOCK から各 LINE 要素の textblock_id を収集する。"""
    tb_idx = 0
    for child in page_elem:
        tag = str(child.tag).upper()
        if tag.endswith("TEXTBLOCK"):
            try:
                tb_conf = float(child.get("CONF", 1.0))
            except (TypeError, ValueError):
                tb_conf = 1.0
            child_lines = child.findall(".//LINE")
            if is_toc_candidate and tb_conf < 0.30 and len(child_lines) == 1 and child_lines[0].get("CONF") is None:
                for l_elem in child_lines:
                    line_to_tb[id(l_elem)] = -999
                continue

            for l_elem in child_lines:
                if id(l_elem) not in line_to_tb:
                    line_to_tb[id(l_elem)] = tb_idx
            tb_idx += 1
        elif tag.endswith("BLOCK"):
            b_type = (child.get("TYPE") or "").strip()
            if b_type not in strict_block_types and (b_type != "柱" or is_toc_candidate):
                for l_elem in child.findall(".//LINE"):
                    if id(l_elem) not in line_to_tb:
                        line_to_tb[id(l_elem)] = tb_idx
                tb_idx += 1


def extract_page_layout_blocks(
    page_elem: ET.Element,
    is_toc_candidate: Optional[bool] = None,
) -> PageLayoutBlocks:
    """
    XML の <PAGE> 要素から以下を分類抽出して PageLayoutBlocks を返す:
    1. 無条件除外対象の <BLOCK TYPE="ノンブル|ルビ|広告"> の矩形リスト
    2. 条件付き除外対象の <BLOCK TYPE="柱"> の矩形リスト
    3. 表組 (<BLOCK TYPE="表組">)・数式/化学式 (<BLOCK TYPE="数式|化学式">)・図版/組織図 (<BLOCK TYPE="図版|組織図">)
    4. 各 <LINE> 要素の id(line_elem) -> textblock_id のマッピング
    """
    if is_toc_candidate is None:
        is_toc_candidate = is_raw_page_likely_toc(page_elem)

    strict_exclusion_rects: List[Tuple[float, float, float, float]] = []
    header_exclusion_rects: List[Tuple[float, float, float, float]] = []
    table_blocks: List[XmlLayoutBlock] = []
    equation_blocks: List[XmlLayoutBlock] = []
    figure_blocks: List[XmlLayoutBlock] = []
    line_to_tb: Dict[int, int] = {}

    strict_block_types = ("ノンブル", "ルビ") if is_toc_candidate else ("ノンブル", "ルビ", "広告")

    for block_elem in page_elem.findall(".//BLOCK"):
        b_type = (block_elem.get("TYPE") or "").strip()
        bx, by, bw, bh, b_conf = _parse_block_geom(block_elem)

        if b_type in strict_block_types:
            if bw > 0 and bh > 0:
                strict_exclusion_rects.append((bx, by, bx + bw, by + bh))
            for child_line in block_elem.findall(".//LINE"):
                line_to_tb[id(child_line)] = -999
        elif b_type == "柱" and not is_toc_candidate:
            if bw > 0 and bh > 0:
                header_exclusion_rects.append((bx, by, bx + bw, by + bh))
        elif b_type == "表組" and bw > 0 and bh > 0:
            table_blocks.append(XmlLayoutBlock(b_type, "table", bx, by, bw, bh, b_conf))
        elif b_type in ("数式", "化学式") and b_conf >= 0.25 and bw >= 16.0 and bh >= 16.0:
            kind = "equation" if b_type == "数式" else "chemical"
            equation_blocks.append(XmlLayoutBlock(b_type, kind, bx, by, bw, bh, b_conf))
        elif b_type in ("図版", "組織図") and b_conf >= 0.30 and bw >= 16.0 and bh >= 16.0:
            kind = "figure" if b_type == "図版" else "chart"
            figure_blocks.append(XmlLayoutBlock(b_type, kind, bx, by, bw, bh, b_conf))

    _collect_line_to_tb_mapping(page_elem, strict_block_types, is_toc_candidate, line_to_tb)

    return PageLayoutBlocks(
        strict_exclusion_rects=strict_exclusion_rects,
        header_exclusion_rects=header_exclusion_rects,
        table_blocks=table_blocks,
        equation_blocks=equation_blocks,
        figure_blocks=figure_blocks,
        line_to_tb=line_to_tb,
    )


def extract_layout_blocks_and_line_mapping(
    page_elem: ET.Element,
    is_toc_candidate: Optional[bool] = None,
) -> Tuple[List[Tuple[float, float, float, float]], List[Tuple[float, float, float, float]], Dict[int, int]]:
    """
    後方互換ラッパー: extract_page_layout_blocks() の結果から
    (strict_exclusion_rects, header_exclusion_rects, line_to_tb) の 3 要素タプルを返す。
    """
    blocks = extract_page_layout_blocks(page_elem, is_toc_candidate=is_toc_candidate)
    return blocks.strict_exclusion_rects, blocks.header_exclusion_rects, blocks.line_to_tb


def is_line_inside_exclusion_rect(
    x: int, y: int, w: int, h: int, exclusion_rects: List[Tuple[float, float, float, float]]
) -> bool:
    """行の中心または面積の過半が除外BLOCK（柱・ノンブル・ルビ・広告）に含まれるか判定"""
    if not exclusion_rects or w <= 0 or h <= 0:
        return False
    cx = x + w * 0.5
    cy = y + h * 0.5
    line_area = float(w * h)
    for rx1, ry1, rx2, ry2 in exclusion_rects:
        if rx1 <= cx <= rx2 and ry1 <= cy <= ry2:
            return True
        ix1, iy1 = max(float(x), rx1), max(float(y), ry1)
        ix2, iy2 = min(float(x + w), rx2), min(float(y + h), ry2)
        if ix2 > ix1 and iy2 > iy1:
            inter = (ix2 - ix1) * (iy2 - iy1)
            if inter / line_area >= 0.55:
                return True
    return False


def is_excluded_page_line(
    raw_str: str,
    l_type: str,
    x: int,
    y: int,
    w: int,
    h: int,
    page_w: int,
    page_h: int,
    is_toc_candidate: bool,
    strict_exclusion_rects: List[Tuple[float, float, float, float]],
    header_exclusion_rects: List[Tuple[float, float, float, float]],
    doc_ctx: Optional[DocumentContext],
) -> bool:
    """画面端ノイズ・ノンブル・柱（ランニングヘッダー）等として除外すべき行かを判定する。"""
    if "Google Chrome" in raw_str or "Microsoft Edge" in raw_str or "Mozilla Firefox" in raw_str:
        return True
    if is_toc_candidate:
        if l_type in ("ノンブル", "ルビ"):
            return True
    elif l_type in ("広告文字", "ノンブル", "柱", "ルビ"):
        return True

    if is_line_inside_exclusion_rect(x, y, w, h, strict_exclusion_rects):
        return True

    char_size = min(w, h)
    if is_line_inside_exclusion_rect(x, y, w, h, header_exclusion_rects):
        is_protected_section_banner = (
            len(raw_str) >= 4
            and not _is_non_heading_noise(raw_str)
            and (
                ("●" in raw_str and char_size >= 13)
                or (("タイトル" in l_type or bool(RE_CHAPTER_HEADING.match(raw_str))) and char_size >= 15)
            )
        )
        if not is_protected_section_banner:
            return True

    if re.match(r"^[0-9０-９\-―─—]{1,4}$", raw_str):
        if y < page_h * 0.06 or (y + h) > page_h * 0.94 or x < page_w * 0.05 or (x + w) > page_w * 0.95:
            return True

    if doc_ctx and doc_ctx.running_headers and char_size < 32:
        norm_r = normalize_for_match(raw_str)
        is_at_page_edge = (
            y < page_h * 0.14 or (y + h) > page_h * 0.86 or x < page_w * 0.10 or (x + w) > page_w * 0.90
        )
        if is_at_page_edge and norm_r:
            if norm_r in doc_ctx.running_headers:
                return True
            if char_size <= 24 and any(
                (len(rh) >= 5 and len(norm_r) >= 4 and (rh in norm_r or norm_r in rh))
                or difflib.SequenceMatcher(None, norm_r, rh).ratio() >= 0.80
                for rh in doc_ctx.running_headers
            ):
                return True
    return False


def _is_repetitive_token_hallucination(text: str, conf: float = 1.0) -> bool:
    """空白区切り単語の異常な反復（例: 'the the the hithe hithe...'）によるOCR誤読を判定する。"""
    s_lower = text.strip().lower()
    tokens = s_lower.split()
    if len(tokens) < 6:
        return False
    unique_ratio = len(set(tokens)) / len(tokens)
    has_triple_repeat = bool(re.search(r"(?:^|\s)(\S+)(?:\s+\1){2,}(?:\s|$)", s_lower))
    if has_triple_repeat and (conf < 0.70 or unique_ratio <= 0.55):
        return True
    if len(tokens) >= 8 and unique_ratio <= 0.45:
        return True
    return False


def is_ocr_garbage_line(
    raw_str: str,
    conf: float,
    x: int,
    y: int,
    w: int,
    h: int,
    page_w: int,
    page_h: int,
    is_vertical: bool,
) -> bool:
    """低信頼度または装飾誤読による明らかなOCRゴミ行を判定する。"""
    s = raw_str.strip()
    if not s:
        return True

    # 1. 横書きページ左右最端の縦長タブ（見開き端の「CATEGORY 妊娠中」等）
    if not is_vertical and page_w > 0:
        is_side_edge = (x < page_w * 0.035) or (x + w > page_w * 0.965)
        if is_side_edge and h > max(w * 2.2, 40):
            return True

    # 2. 同一文字または短い文字列パターンの反復（罫線・QRコード・イラストの誤読:
    #    材材材..., 0000..., EEEE..., 田田田..., 問題問題問題問題...）
    if re.search(r"(.)\1{3,}", s):
        # "……" や "───" 等の正当なリーダー記号だけでない場合、または長い反復を含む場合
        if conf < 0.75 or re.search(r"([^\s…‥ー―─\-・\.0-9０-９])\1{3,}", s) or re.search(r"(.)\1{6,}", s):
            return True
    m_rep = re.search(r"([^\s…‥ー―─\-・\.0-9０-９]{2,4})\1{3,}", s)
    if m_rep:
        compact_len = len(re.sub(r"\s+", "", s))
        if (
            len(m_rep.group(0)) >= max(8, int(compact_len * 0.5))
            or re.search(r"([^\s…‥ー―─\-・\.0-9０-９]{2,4})\1{4,}", s)
        ):
            return True

    # 2b. 空白区切り単語の異常な反復（装飾帯・フッター線の英文ループ誤読）
    if _is_repetitive_token_hallucination(s, conf):
        return True

    # 3. 低信頼度かつ不自然な数字・記号・英字羅列・無意味な2文字以下反復
    if conf < 0.50:
        # 数字と記号のみ（単位や有効な短文なし）
        if re.match(r"^[0-9０-９\.,\-\s　%％]+$", s) and (len(s) >= 6 or "." in s):
            return True
        # 1〜2文字の孤立ゴミ（意味のある漢数字や有効短語以外）
        if len(s) <= 2 and not any(is_cjk_char(ch) for ch in s):
            return True
        # 低信頼度で同じかな1文字だけの反復（「いい」等）や記号混じり2文字（「ヽン」等）
        if len(s) <= 2 and (len(set(s)) == 1 or any(ch in "ヽヾゝゞ〃仝々〆〇" for ch in s)):
            return True

    # 4. 縦書き装飾タブ誤読パターン（例: "ANOD31VO妊娠中", "AWOD3IVO 子育てサポート", "AgooatvC産後"）
    if conf < 0.85 and re.match(r"^[A-Za-z][A-Za-z0-9]{4,}\s*[ぁ-んァ-ヶ一-龠]", s):
        if not re.match(r"^(Chapter|CHAPTER|Part|PART|INDEX|Section|LINE|PDF|EPUB|Wi-?Fi)", s):
            return True

    return False


def reorder_horizontal_spread_lines(
    lines: List[StructuredLine], page_w: int, page_h: int
) -> List[StructuredLine]:
    """
    後方互換ラッパー: 横書き見開き・複合ページ（WIDTH > HEIGHT * 1.2）の論理読み順を
    H-XYCut++ (md_reading_order.reorder_page_lines) で再構築する。
    """
    if not lines or page_w <= 0 or page_h <= 0 or page_w <= page_h * 1.2:
        return list(lines)

    from kkocr.md_reading_order import reorder_page_lines

    return reorder_page_lines(lines, page_w, page_h, is_vertical=False)


def reorder_horizontal_page_lines(
    lines: List[StructuredLine], page_w: int, page_h: int
) -> List[StructuredLine]:
    """
    後方互換ラッパー: 単一ページ／見開きページ両対応で横書きページの論理読み順を
    H-XYCut++ (md_reading_order.reorder_page_lines) で再構築する。
    """
    if not lines or page_w <= 0 or page_h <= 0:
        return list(lines)

    from kkocr.md_reading_order import reorder_page_lines

    return reorder_page_lines(lines, page_w, page_h, is_vertical=False)


def extract_raw_structured_lines(
    raw_lines: List[ET.Element],
    line_to_tb: Dict[int, int],
    page_idx: int,
    page_w: int,
    page_h: int,
    is_vertical: bool,
    is_toc_candidate: bool,
    strict_exclusion_rects: List[Tuple[float, float, float, float]],
    header_exclusion_rects: List[Tuple[float, float, float, float]],
    ink_map: Optional[np.ndarray],
    doc_ctx: Optional[DocumentContext],
    suppressed_line_ids: Optional[Set[int]] = None,
) -> List[StructuredLine]:
    """XMLのLINE要素群をフィルタリング・濃度計測して StructuredLine リストへ変換する。"""
    parsed_lines: List[StructuredLine] = []
    for idx, l_elem in enumerate(raw_lines):
        if suppressed_line_ids and id(l_elem) in suppressed_line_ids:
            continue
        tb_id = line_to_tb.get(id(l_elem), -1)
        if tb_id == -999:
            continue
        raw_str = (l_elem.get("STRING") or "").strip()
        if not raw_str:
            continue
        l_type = (l_elem.get("TYPE") or "本文").strip()
        x = int(l_elem.get("X", 0))
        y = int(l_elem.get("Y", 0))
        w = int(l_elem.get("WIDTH", 0))
        h = int(l_elem.get("HEIGHT", 0))
        try:
            conf = float(l_elem.get("CONF", 1.0))
        except (TypeError, ValueError):
            conf = 1.0

        if is_ocr_garbage_line(raw_str, conf, x, y, w, h, page_w, page_h, is_vertical):
            continue

        if is_excluded_page_line(
            raw_str, l_type, x, y, w, h, page_w, page_h,
            is_toc_candidate, strict_exclusion_rects, header_exclusion_rects, doc_ctx,
        ):
            continue

        try:
            order = int(float(l_elem.get("ORDER", idx)))
        except (TypeError, ValueError):
            order = idx

        first_ink_pos, mean_ink = measure_line_ink(ink_map, x, y, w, h, is_vertical)
        cleaned_str = _clean_border_artifact_text(raw_str, y, first_ink_pos, is_vertical)
        cleaned_str = _normalize_cjk_spacing(cleaned_str)
        if not cleaned_str:
            continue

        is_cap = l_type in ("キャプション", "割注", "頭注") or bool(
            re.match(r"^[↓↑←→⇒⇐※]", cleaned_str) and len(cleaned_str) <= 35
        )
        parsed_lines.append(
            StructuredLine(
                page_idx=page_idx,
                order=order,
                text=cleaned_str,
                line_type=l_type,
                x=x,
                y=y,
                width=w,
                height=h,
                is_vertical=is_vertical,
                first_ink_pos=first_ink_pos,
                mean_ink=mean_ink,
                textblock_id=tb_id,
                conf=conf,
                is_caption_or_note=is_cap,
            )
        )
    return parsed_lines


def apply_paragraph_boundary(
    line: StructuredLine,
    prev_line: Optional[StructuredLine],
    cur_normal_start: float,
    cur_column_end: float,
    normal_line_step: float,
    baseline_thickness: float,
    is_vertical: bool,
) -> None:
    """座標・行間・行末余白から段落開始・終了フラグを設定する。"""
    indent_px = line.first_ink_pos - cur_normal_start
    indent_thresh = max(16.0, baseline_thickness * 0.72) if is_vertical else max(14.0, baseline_thickness * 0.75)
    if indent_px >= indent_thresh:
        line.starts_new_para = True

    if prev_line is not None and prev_line.heading_level == 0 and not prev_line.is_caption_or_note:
        if prev_line.textblock_id == line.textblock_id and prev_line.column_id == line.column_id:
            gap = (prev_line.x - line.x) if is_vertical else (line.y - prev_line.y)
            if gap >= normal_line_step * 1.55:
                line.starts_new_para = True

    if is_vertical:
        if (line.y + line.height) < cur_column_end - max(38.0, baseline_thickness * 1.5):
            line.ends_para = True
    else:
        if (line.x + line.width) < cur_column_end - max(45.0, baseline_thickness * 1.8):
            line.ends_para = True
