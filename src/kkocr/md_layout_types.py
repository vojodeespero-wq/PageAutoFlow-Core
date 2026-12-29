"""PageAutoFlow Markdown/PDF 共有レイアウトデータ型定義。

`md_layout_utils` と `md_reading_order` の循環参照を防ぐため、
純粋なデータクラス定義（`StructuredLine`, `XmlLayoutBlock`）を分離して保持する。
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Optional, Tuple


@dataclass
class StructuredLine:
    """1行分の構造化解析データ"""

    page_idx: int
    order: int
    text: str
    line_type: str  # "タイトル本文", "本文", "注記", "キャプション" 等
    x: int
    y: int
    width: int
    height: int
    is_vertical: bool = True
    first_ink_pos: int = 0   # 縦書き時は上端からの実文字開始Y座標、横書き時は左端からのX座標
    mean_ink: float = 0.0    # 文字ストロークの太さ・濃さ指標
    heading_level: int = 0   # 0: 本文, 1: #, 2: ##, 3: ###
    is_bold_line: bool = False
    speaker_prefix: str = ""  # 行頭の太字話者名・ラベル（例: "望月", "内田"）
    starts_new_para: bool = False
    ends_para: bool = False
    textblock_id: int = -1    # 所属する <TEXTBLOCK> のインデックス (-1は独立行)
    conf: float = 1.0         # OCR行信頼度 (0.0〜1.0)
    is_caption_or_note: bool = False  # キャプション・頭注・割注・クレジット等の非本文ストリーム行
    is_toc_item: bool = False         # 目次ページ内の箇条書き項目 (- 項目)
    is_toc_chapter: bool = False      # 目次ページ内の章見出し (**第X章 ...**)
    list_marker: str = ""             # 箇条書き・番号付きリストマーカー ("-", "1." 等)
    table_markdown: str = ""          # 表領域として確定した場合の GFM テーブル文字列
    column_id: int = 0                # 所属カラムID（多段組対応）
    column_bbox: Optional[Tuple[float, float, float, float]] = None  # 所属カラムの外接矩形 (x1, y1, x2, y2)
    visual_region: Optional[Any] = None  # 非テキスト領域（図版・数式・化学式・図表・QR）の仮想行参照

    @property
    def is_visual_region(self) -> bool:
        """非テキスト領域の仮想行かどうかを返す。"""
        return self.visual_region is not None


@dataclass
class XmlLayoutBlock:
    """XML の <BLOCK> 要素（表組・数式・化学式・図版・組織図）を表すデータクラス"""

    block_type: str  # "表組" | "数式" | "化学式" | "図版" | "組織図"
    kind: str        # "table" | "equation" | "chemical" | "figure" | "chart"
    x: float
    y: float
    width: float
    height: float
    conf: float = 1.0
    caption_hint: str = ""  # 吸収された式番号など（例: "(2.3)"）

    @property
    def x1(self) -> float:
        return self.x

    @property
    def y1(self) -> float:
        return self.y

    @property
    def x2(self) -> float:
        return self.x + self.width

    @property
    def y2(self) -> float:
        return self.y + self.height

    @property
    def bbox(self) -> Tuple[float, float, float, float]:
        return (self.x, self.y, self.x + self.width, self.y + self.height)
