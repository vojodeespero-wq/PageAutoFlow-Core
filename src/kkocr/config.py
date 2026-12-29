"""
PageAutoFlow 設定管理モジュール
"""
import json
import math
from typing import Any, Dict, Optional

from kkocr.constants import (
    CONFIG_FILE,
    DEFAULT_BROWSER_URL,
    DIR_DEFAULT_OUTPUT,
    RESOLUTION_FHD,
    TEXT_WATERMARK_MODES,
)
from kkocr.logger import get_logger

logger = get_logger("kkocr.config")

DEFAULT_CONFIG: Dict[str, Any] = {
    # UI表示言語 ('ja': 日本語 / 'en': English)
    "language": "ja",
    # UI表示モード ('easy': イージーモード / 'expert': エキスパートモード)
    "ui_mode": "easy",
    # キャプチャ方式 ('browser': ブラウザキャプチャ, 'screen': デスクトップ画面キャプチャ)
    "capture_mode": "browser",
    "virtual_browser": True,
    # ブラウザ設定
    "browser_type": "auto",  # 使用ブラウザ ('auto': 自動, 'chromium': Chrome/Edge, 'firefox': Firefox)
    "browser_url": DEFAULT_BROWSER_URL,
    "resolution": "fhd",  # 'hd', 'fhd', 'wuxga', 'wqhd', '4k', '8k', 'tablet_portrait', 'fhd_portrait'
    "dpr": 1.0,
    "auto_max_resolution": False,  # 最高解像度でキャプチャ（8K事前調査による解像度・DPR自動最適化）
    "auto_max_resolution_limit": "8k",  # 事前調査時の最大許容上限およびベクター主体時の基準解像度
    "browser_background": True,  # キャプチャ実行中のブラウザ画面オフスクリーン退避（ちらつき・スライド防止）
    "browser_restart_from_url": False,  # 開始時にスタートURL（1ページ目）を開き直す
    "browser_capture_region": None,  # ブラウザ基準座標系での選択範囲 [left, top, width, height]
    "browser_region_base_size": list(RESOLUTION_FHD),
    "browser_padding": 4,  # 四方の見切れ防止用安全余白 (px)
    # 選択範囲 (left, top, width, height) - デスクトップ画面キャプチャ用
    "capture_region": None,
    # 読み取り範囲の枠線ガイド表示 (デスクトップ画面キャプチャ時)
    "show_guide": True,
    # OCR文字認識を実行するかどうか
    "enable_ocr": True,
    # ページめくりキー ('left', 'right', 'space', 'pagedown')
    "flip_key": "left",
    # めくりキーを手動固定したかどうか (False時は事前確認による自動判定を優先)
    "flip_key_manual": False,
    # ページめくり間隔 (秒)
    "flip_interval": 0.8,
    # ページめくり間隔の振れ幅 (0〜50%)
    "flip_interval_jitter_pct": 0,
    # 最大ページ数 (0 は制限なし)
    "max_pages": 0,
    # 最終ページ自動検知
    "auto_detect_end": True,
    # 開始時に最初の2ページをプレビュー確認
    "initial_preview_check": True,
    # ページ差分判定の閾値 (MAE: 0.0〜255.0)
    "diff_threshold": 1.5,
    # 見開き左右分割スキャン設定
    "split_spread": False,  # 見開きを中央分割線で左右2ページに分割して保存
    "spread_split_ratio": 0.5,  # 見開き分割位置の横方向比率 (0.1〜0.9, 標準 0.5)
    "spread_order": "auto",  # 分割順: "auto"(めくり方向連動), "rtl"(右→左), "ltr"(左→右)
    # テキスト整形・出力オプション
    "text_mode": "markdown",  # "markdown" / "plain" / "ocr_attr"
    "output_markdown": True,
    "insert_page_delimiter": False,
    "merge_paragraphs": True,
    # 画像・個別出力の保存
    "save_captured_images": False,
    "save_individual_ocr": False,
    # PDF出力オプション
    "auto_save_pdf": False,
    "pdf_mode": "searchable",  # "searchable" / "rendered" / "image"
    # EPUB電子書籍出力オプション
    "auto_save_epub": False,
    "epub_mode": "reflow",
    # セキュリティ・トレーサビリティ設定（無断配布の抑止・照合補助）
    "show_qr_stamp": False,  # 可視QRコードスタンプの表示（OFF時でも不可視トレーサビリティ署名は設定に応じて付与されます）
    "enable_traceability": True,  # v2トレーサビリティ署名・メタデータの付与
    "enable_pdf_protection": True,  # PDFページ編集ロック（パスワード不要で閲覧・テキストコピー・印刷を許可）
    "custom_label": "",  # 任意ラベル（最大32文字、出力ファイル内に表示可）
    "text_watermark_mode": "none",  # テキスト/Markdown ゼロ幅透かし ("none": なし[既定] / "tail": 末尾1箇所)
    "clipboard_watermark": False,  # クリップボードコピー時のゼロ幅透かし付与（既定: False）
    # 出力先ディレクトリ
    "output_dir": DIR_DEFAULT_OUTPUT,
}


def get_config_default(key: str, fallback: Any = None) -> Any:
    """DEFAULT_CONFIG から既定値を安全に取得する。"""
    return DEFAULT_CONFIG.get(key, fallback)


def normalize_language(value: Any) -> str:
    """表示言語設定値を 'ja' または 'en' へ正規化する。"""
    raw = str(value or "").strip().lower()
    if raw in ("en", "eng", "english", "英語"):
        return "en"
    if raw in ("ja", "jp", "jpn", "japanese", "日本語"):
        return "ja"
    if raw.startswith("en"):
        return "en"
    return "ja"


def _parse_finite_float(value: Any, default: float) -> float:
    """任意値を有限浮動小数点数へ変換し、失敗・空値時は default を返す。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    try:
        parsed = float(value)
        return parsed if math.isfinite(parsed) else default
    except (TypeError, ValueError):
        return default


def _parse_int_value(value: Any, default: int) -> int:
    """任意値を整数へ変換し、失敗・空値時は default を返す。"""
    if value is None or (isinstance(value, str) and not value.strip()):
        return default
    try:
        parsed = float(value)
        if not math.isfinite(parsed):
            return default
        return int(parsed)
    except (TypeError, ValueError):
        return default


def clamp_flip_interval(value: Any, default: Optional[float] = None) -> float:
    """ページめくり間隔(秒)を下限 0.0 以上へ正規化する（0.0 は描画検知最速めくり）。"""
    fallback = float(DEFAULT_CONFIG["flip_interval"]) if default is None else float(default)
    return max(0.0, _parse_finite_float(value, fallback))


def is_smart_flip_interval(value: Any) -> bool:
    """めくり待機間隔が 0 秒（描画検知最速めくり）かどうかを判定する。"""
    return clamp_flip_interval(value) <= 0.0


def clamp_flip_interval_jitter_pct(value: Any, default: Optional[int] = None) -> int:
    """ページめくり間隔の振れ幅(%)を 0〜50 の整数へ正規化する。"""
    fallback = (
        int(DEFAULT_CONFIG["flip_interval_jitter_pct"]) if default is None else int(default)
    )
    return max(0, min(50, _parse_int_value(value, fallback)))


def clamp_max_pages(value: Any, default: Optional[int] = None) -> int:
    """最大ページ数を 0 以上の整数へ正規化する。"""
    fallback = int(DEFAULT_CONFIG["max_pages"]) if default is None else int(default)
    return max(0, _parse_int_value(value, fallback))


def clamp_browser_padding(value: Any, default: Optional[int] = None) -> int:
    """ブラウザキャプチャ安全余白(px)を 0 以上の整数へ正規化する。"""
    fallback = int(DEFAULT_CONFIG["browser_padding"]) if default is None else int(default)
    return max(0, _parse_int_value(value, fallback))


def normalize_text_watermark_mode(value: Any) -> str:
    """テキスト/Markdown のゼロ幅透かしモードを 'none' または 'tail' へ正規化する。"""
    raw = str(value or "").strip().lower()
    if raw in TEXT_WATERMARK_MODES:
        return raw
    return "none"


def load_config() -> Dict[str, Any]:
    """設定ファイルを読み込み、デフォルト値とマージして返す"""
    config = DEFAULT_CONFIG.copy()
    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                saved = json.load(f)
                if isinstance(saved, dict):
                    config.update(saved)
        except Exception as e:
            logger.warning("設定読み込みエラー: %s", e, exc_info=True)
    # 旧 v1 設定キーは後方互換を残さず完全除去する
    config.pop("custom_user_id", None)
    # 過去セッションの逆方向URLめくり(url_page_prev)が残っていると1ページ目開始時にめくれないため自動正規化
    flip_tok = str(config.get("flip_key", "left") or "left").strip().split()[0].lower()
    if flip_tok == "url_page_prev":
        config["flip_key"] = "url_page"
        config["flip_key_manual"] = False
    config["language"] = normalize_language(config.get("language", "ja"))
    config["text_watermark_mode"] = normalize_text_watermark_mode(
        config.get("text_watermark_mode", "none")
    )
    config["clipboard_watermark"] = bool(config.get("clipboard_watermark", False))
    config["custom_label"] = str(config.get("custom_label") or "")
    # 廃止設定の固定値正規化（過去の config.json に残った旧値を無効化）
    config["auto_detect_end"] = True
    config["initial_preview_check"] = True
    config["auto_save_pdf"] = False
    config["auto_save_epub"] = False
    return config


def save_config(config: Dict[str, Any]) -> None:
    """設定ファイルを保存する"""
    try:
        CONFIG_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(CONFIG_FILE, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
    except Exception as e:
        logger.error("設定保存エラー: %s", e, exc_info=True)
