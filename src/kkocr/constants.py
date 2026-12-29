"""
PageAutoFlow アプリケーション定数モジュール
"""
import os
import sys
from pathlib import Path
from typing import Any, Dict, Tuple, Union

# アプリケーション基本情報
APP_NAME = "PageAutoFlow"
APP_DESCRIPTION = "スキャンPDF・Web資料・画面文書のローカルOCR＆デジタル文書化ツール"
APP_DESCRIPTION_EN = "Local OCR & Digital Document Conversion Tool for PDFs & On-Screen Documents"
SUPPORTED_LANGUAGES: Tuple[str, ...] = ("ja", "en")


def get_user_data_dir() -> Path:
    """
    ユーザー書き込みデータ（設定・ライセンス・ログ・一時作業ファイル）の保存先ディレクトリを返す。
    - 環境変数 PAGEAUTOFLOW_DATA_DIR が設定されている場合はそのパスを使用する。
    - PyInstaller 凍結実行時（MSIX / Program Files 配布含む）は %LOCALAPPDATA%\\PageAutoFlow を返す。
    - 通常の開発実行時はリポジトリルートを返す。
    """
    override = os.environ.get("PAGEAUTOFLOW_DATA_DIR", "").strip()
    if override:
        return Path(override).expanduser().resolve()
    if getattr(sys, "frozen", False):
        local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
        if local_app_data:
            return Path(local_app_data) / APP_NAME
        return Path.home() / "AppData" / "Local" / APP_NAME
    return Path(__file__).resolve().parent.parent.parent


def get_app_base_dir() -> Path:
    """
    アプリケーションの基準ディレクトリ（設定・ログ・出力の基準）を返す。
    凍結実行時（MSIX / インストーラー配布）でも書き込み可能なユーザーデータ領域を返す。
    """
    return get_user_data_dir()


def get_bundle_dir() -> Path:
    """
    同梱リソース（ndlocr-lite, docs 等・読み取り専用）の基準ディレクトリを返す。
    PyInstaller 凍結実行時は sys._MEIPASS（または実行ファイル配置先）、通常実行時はリポジトリルートを返す。
    """
    if getattr(sys, "frozen", False):
        if hasattr(sys, "_MEIPASS"):
            return Path(sys._MEIPASS)
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def resolve_app_path(path_or_name: Union[str, Path]) -> Path:
    """
    相対パスをアプリケーション基準ディレクトリ配下へ解決する。絶対パスはそのまま返す。
    """
    p = Path(path_or_name)
    if p.is_absolute():
        return p
    return get_app_base_dir() / p


# 設定ファイル・ログ出力先
CONFIG_FILE = get_app_base_dir() / "config.json"
LOG_DIR_NAME = "logs"
LOG_FILE_NAME = "pageautoflow.log"


# キーストア（DPAPI保護秘密鍵・バックアップ）定数
KEYSTORE_DIR_NAME = "PageAutoFlow"
KEYSTORE_FALLBACK_DIR_NAME = ".pageautoflow"
KEYSTORE_FILE_NAME = "keystore.bin"
KEYSTORE_BACKUP_EXT = ".pafkey"

# テキスト/Markdown ゼロ幅透かしモード
TEXT_WATERMARK_MODES: Tuple[str, ...] = ("none", "tail")

# 出力メタデータ用の既定作成者表記（PIIを含めない固定値）
PAF_METADATA_CREATOR = "PageAutoFlow"

# デフォルト設定値
DEFAULT_BROWSER_URL = "https://example.com/"

# 作業用ディレクトリ
DIR_TEMP_CAPTURES = "temp_captures"
DIR_TEMP_OUT = "temp_out"
DIR_TEMP_SINGLE_TEST = "temp_single_test"
DIR_DEFAULT_OUTPUT = "output"
DIR_BROWSER_PROFILE = "browser_profile"

# 解像度・ビューポート定数 (幅, 高さ)
RESOLUTION_HD: Tuple[int, int] = (1280, 720)
RESOLUTION_FHD: Tuple[int, int] = (1920, 1080)
RESOLUTION_WUXGA: Tuple[int, int] = (1920, 1200)
RESOLUTION_WQHD: Tuple[int, int] = (2560, 1440)
RESOLUTION_4K: Tuple[int, int] = (3840, 2160)
RESOLUTION_8K: Tuple[int, int] = (7680, 4320)
RESOLUTION_TABLET_PORTRAIT: Tuple[int, int] = (1536, 2048)
RESOLUTION_FHD_PORTRAIT: Tuple[int, int] = (1080, 1920)

# 実出力ピクセルの安全上限（8K 相当 = 7680×4320）
MAX_SAFE_CAPTURE_PIXELS: int = RESOLUTION_8K[0] * RESOLUTION_8K[1]

# ブラウザモード用 解像度プリセット定義（表示順）
RESOLUTION_PRESETS: Dict[str, Dict[str, Any]] = {
    "hd": {
        "label": f"HD ({RESOLUTION_HD[0]}×{RESOLUTION_HD[1]})",
        "width": RESOLUTION_HD[0],
        "height": RESOLUTION_HD[1],
        "scale": 1.0,
    },
    "fhd": {
        "label": f"標準 ({RESOLUTION_FHD[0]}×{RESOLUTION_FHD[1]})",
        "width": RESOLUTION_FHD[0],
        "height": RESOLUTION_FHD[1],
        "scale": 1.0,
    },
    "wuxga": {
        "label": f"WUXGA ({RESOLUTION_WUXGA[0]}×{RESOLUTION_WUXGA[1]})",
        "width": RESOLUTION_WUXGA[0],
        "height": RESOLUTION_WUXGA[1],
        "scale": 1.0,
    },
    "wqhd": {
        "label": f"WQHD ({RESOLUTION_WQHD[0]}×{RESOLUTION_WQHD[1]})",
        "width": RESOLUTION_WQHD[0],
        "height": RESOLUTION_WQHD[1],
        "scale": 1.0,
    },
    "4k": {
        "label": f"4K ({RESOLUTION_4K[0]}×{RESOLUTION_4K[1]})",
        "width": RESOLUTION_4K[0],
        "height": RESOLUTION_4K[1],
        "scale": 2.0,
    },
    "8k": {
        "label": f"8K ({RESOLUTION_8K[0]}×{RESOLUTION_8K[1]})",
        "width": RESOLUTION_8K[0],
        "height": RESOLUTION_8K[1],
        "scale": 1.0,
    },
    "tablet_portrait": {
        "label": f"タブレット縦 ({RESOLUTION_TABLET_PORTRAIT[0]}×{RESOLUTION_TABLET_PORTRAIT[1]})",
        "width": RESOLUTION_TABLET_PORTRAIT[0],
        "height": RESOLUTION_TABLET_PORTRAIT[1],
        "scale": 1.0,
    },
    "fhd_portrait": {
        "label": f"縦長FHD ({RESOLUTION_FHD_PORTRAIT[0]}×{RESOLUTION_FHD_PORTRAIT[1]})",
        "width": RESOLUTION_FHD_PORTRAIT[0],
        "height": RESOLUTION_FHD_PORTRAIT[1],
        "scale": 1.0,
    },
}

# 自動最高解像度検出時の上限・ベクター主体時基準キー（昇順）
AUTO_MAX_RESOLUTION_LIMIT_KEYS: Tuple[str, ...] = ("fhd", "wqhd", "4k", "8k")

RESOLUTIONS: Dict[str, Tuple[int, int]] = {
    key: (spec["width"], spec["height"])
    for key, spec in RESOLUTION_PRESETS.items()
}


def normalize_resolution_key(value: Any) -> str:
    """設定値・UIラベル・解像度表記から正規の解像度キーを返す（不明時は 'fhd'）。"""
    raw = str(value or "").strip().lower()
    if not raw:
        return "fhd"
    if raw in RESOLUTION_PRESETS:
        return raw
    # ラベルや寸法文字列からの逆引き（例: "4K (3840×2160)", "1536×2048", "1536x2048"）
    normalized = raw.replace("x", "×")
    for key, spec in RESOLUTION_PRESETS.items():
        if raw == spec["label"].lower():
            return key
        dims = f"{spec['width']}×{spec['height']}"
        if dims in normalized:
            return key
    if "8k" in raw:
        return "8k"
    if "4k" in raw:
        return "4k"
    if "wqhd" in raw:
        return "wqhd"
    if "wuxga" in raw:
        return "wuxga"
    if "タブレット" in raw or "tablet" in raw:
        return "tablet_portrait"
    if "縦長" in raw or "portrait" in raw:
        return "fhd_portrait"
    if "標準" in raw or "standard" in raw or "fhd" in raw:
        return "fhd"
    if "hd" in raw and "fhd" not in raw:
        return "hd"
    return "fhd"


def get_resolution_size(key: Any) -> Tuple[int, int]:
    """解像度キー（またはラベル）に対応する (幅, 高さ) を返す。"""
    norm = normalize_resolution_key(key)
    return RESOLUTIONS.get(norm, RESOLUTION_FHD)


def get_resolution_label(key: Any, lang: str = "ja") -> str:
    """解像度キーに対応するUI表示ラベルを返す。"""
    norm = normalize_resolution_key(key)
    if str(lang or "ja").strip().lower().startswith("en"):
        w, h = RESOLUTIONS.get(norm, RESOLUTION_FHD)
        if norm == "fhd":
            return f"Standard ({w}×{h})"
        if norm == "tablet_portrait":
            return f"Tablet Portrait ({w}×{h})"
        if norm == "fhd_portrait":
            return f"Portrait FHD ({w}×{h})"
    return str(RESOLUTION_PRESETS[norm]["label"])


def normalize_auto_max_limit_key(value: Any) -> str:
    """最高解像度自動検出時の上限キーを正規化する（不明時は '8k'）。"""
    raw = str(value or "").strip().lower()
    if not raw:
        return "8k"
    normalized = raw.replace("x", "×")
    for key in AUTO_MAX_RESOLUTION_LIMIT_KEYS:
        spec = RESOLUTION_PRESETS[key]
        dims = f"{spec['width']}×{spec['height']}"
        if raw == key or raw.startswith(key + " ") or dims in normalized:
            return key
    if "8k" in raw:
        return "8k"
    if "4k" in raw:
        return "4k"
    if "wqhd" in raw:
        return "wqhd"
    if "標準" in raw or "standard" in raw or "fhd" in raw:
        return "fhd"
    return "8k"


def get_auto_max_limit_label(key: Any, lang: str = "ja") -> str:
    """最高解像度上限キーに対応するUI表示ラベルを返す。"""
    norm = normalize_auto_max_limit_key(key)
    if str(lang or "ja").strip().lower().startswith("en"):
        return f"Up to {get_resolution_label(norm, lang='en')}"
    return f"{get_resolution_label(norm, lang='ja')} まで"


def clamp_dpr_for_resolution(res_key: Any, dpr: float) -> float:
    """
    指定解像度に対して実出力ピクセル数が安全上限 (8K相当) を超えないよう DPR を制限する。
    """
    try:
        val = float(dpr)
    except (ValueError, TypeError):
        val = 1.0
    if val <= 0:
        val = 1.0
    w, h = get_resolution_size(res_key)
    if (w * val) * (h * val) > MAX_SAFE_CAPTURE_PIXELS:
        return 1.0
    return val


def is_same_aspect_ratio(
    size_a: Tuple[int, int], size_b: Tuple[int, int], tol: float = 0.02
) -> bool:
    """2つの解像度 (w, h) が同一のアスペクト比（許容誤差内）かを判定する。"""
    w1, h1 = int(size_a[0]), int(size_a[1])
    w2, h2 = int(size_b[0]), int(size_b[1])
    if w1 <= 0 or h1 <= 0 or w2 <= 0 or h2 <= 0:
        return False
    return abs((w1 / h1) - (w2 / h2)) <= tol

# 待機・タイミング定数（秒）
MIN_BROWSER_FLIP_INTERVAL = 0.15
ESC_POLL_INTERVAL_MS = 80

# UI サムネイルストリップ定数
MAX_STRIP_THUMBS = 6

# UI ボタン統一カラーパレット (通常背景色, ホバー背景色)
BTN_COLOR_GO: Tuple[str, str] = ("#16a34a", "#15803d")          # 開始・決定・完了などの最重要実行アクション（緑）
BTN_COLOR_NAV: Tuple[str, str] = ("#0284c7", "#0369a1")         # 次へ・範囲指定・開始手順などの標準アクション（青）
BTN_COLOR_TOOL: Tuple[str, str] = ("#0f766e", "#115e59")        # プレビュー・テスト・読込・移動などの補助ツール系（ティール）
BTN_COLOR_EXPORT_PDF: Tuple[str, str] = ("#107c41", "#0b5a2f")  # PDF出力・保存（深緑）
BTN_COLOR_EXPORT_EPUB: Tuple[str, str] = ("#7c3aed", "#6d28d9") # EPUB出力・保存（紫）
BTN_COLOR_EXPORT_TEXT: Tuple[str, str] = ("#2563eb", "#1d4ed8") # テキスト/Markdown保存（ロイヤルブルー）
BTN_COLOR_VERIFY: Tuple[str, str] = ("#4f46e5", "#4338ca")      # 真正性・検証（インディゴ）
BTN_COLOR_DANGER: Tuple[str, str] = ("#dc2626", "#b91c1c")      # 停止・削除などの危険・中断アクション（赤）
BTN_COLOR_WARN: Tuple[str, str] = ("#b45309", "#92400e")        # リロード・復元・やり直し（アンバー）
BTN_COLOR_DISABLED_BG: Tuple[str, str] = ("gray74", "gray30")   # 無効(グレーアウト)時背景
BTN_COLOR_DISABLED_FG: Tuple[str, str] = ("gray42", "gray62")   # 無効(グレーアウト)時文字色
BTN_COLOR_NEUTRAL_BG: Tuple[str, str] = ("gray75", "gray30")    # 戻る・コピー・キャンセル等ニュートラル背景
BTN_COLOR_NEUTRAL_HOVER: Tuple[str, str] = ("gray65", "gray40") # ニュートラルホバー背景
BTN_COLOR_NEUTRAL_FG: Tuple[str, str] = ("black", "white")      # ニュートラル文字色

# 見開き左右分割の保存順選択肢（詳細設定ダイアログ・UI共通）
SPREAD_ORDER_OPTIONS: Tuple[str, ...] = (
    "自動 (めくり連動)",
    "右 → 左 (右開き)",
    "左 → 右 (左開き)",
)
