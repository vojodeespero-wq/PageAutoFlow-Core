"""
定数整合性テスト
"""
from pathlib import Path
from kkocr.constants import (
    APP_NAME,
    CONFIG_FILE,
    DEFAULT_BROWSER_URL,
    DIR_DEFAULT_OUTPUT,
    DIR_TEMP_CAPTURES,
    DIR_TEMP_OUT,
    DIR_TEMP_SINGLE_TEST,
    RESOLUTION_4K,
    RESOLUTION_8K,
    RESOLUTION_FHD,
    RESOLUTION_FHD_PORTRAIT,
    RESOLUTION_HD,
    RESOLUTION_PRESETS,
    RESOLUTION_TABLET_PORTRAIT,
    RESOLUTION_WQHD,
    RESOLUTION_WUXGA,
    RESOLUTIONS,
    clamp_dpr_for_resolution,
    get_app_base_dir,
    get_auto_max_limit_label,
    get_bundle_dir,
    get_resolution_label,
    get_resolution_size,
    is_same_aspect_ratio,
    normalize_auto_max_limit_key,
    normalize_resolution_key,
    resolve_app_path,
)


def test_app_constants():
    assert APP_NAME == "PageAutoFlow"
    assert isinstance(CONFIG_FILE, Path)
    assert DEFAULT_BROWSER_URL.startswith("https://")


def test_directories():
    for d in [DIR_TEMP_CAPTURES, DIR_TEMP_OUT, DIR_TEMP_SINGLE_TEST, DIR_DEFAULT_OUTPUT]:
        assert isinstance(d, str)
        assert len(d) > 0


def test_resolutions():
    assert RESOLUTION_HD == (1280, 720)
    assert RESOLUTION_FHD == (1920, 1080)
    assert RESOLUTION_WUXGA == (1920, 1200)
    assert RESOLUTION_WQHD == (2560, 1440)
    assert RESOLUTION_4K == (3840, 2160)
    assert RESOLUTION_8K == (7680, 4320)
    assert RESOLUTION_TABLET_PORTRAIT == (1536, 2048)
    assert RESOLUTION_FHD_PORTRAIT == (1080, 1920)
    assert list(RESOLUTIONS.keys()) == [
        "hd",
        "fhd",
        "wuxga",
        "wqhd",
        "4k",
        "8k",
        "tablet_portrait",
        "fhd_portrait",
    ]
    assert set(RESOLUTION_PRESETS.keys()) == set(RESOLUTIONS.keys())
    assert RESOLUTIONS["fhd"] == RESOLUTION_FHD
    assert RESOLUTIONS["4k"] == RESOLUTION_4K
    assert RESOLUTIONS["8k"] == RESOLUTION_8K


def test_resolution_helpers():
    assert normalize_resolution_key("wqhd") == "wqhd"
    assert normalize_resolution_key("WQHD (2560×1440)") == "wqhd"
    assert normalize_resolution_key("8K (7680×4320)") == "8k"
    assert normalize_resolution_key("タブレット縦 (1536×2048)") == "tablet_portrait"
    assert normalize_resolution_key("1080x1920") == "fhd_portrait"
    assert normalize_resolution_key("unknown_value") == "fhd"

    assert get_resolution_size("wuxga") == (1920, 1200)
    assert get_resolution_size("8k") == (7680, 4320)
    assert get_resolution_size("tablet_portrait") == (1536, 2048)
    assert get_resolution_label("hd") == "HD (1280×720)"
    assert get_resolution_label("8k") == "8K (7680×4320)"

    assert normalize_auto_max_limit_key("4K (3840×2160) まで") == "4k"
    assert normalize_auto_max_limit_key("unknown") == "8k"
    assert get_auto_max_limit_label("4k") == "4K (3840×2160) まで"
    assert clamp_dpr_for_resolution("8k", 2.0) == 1.0
    assert clamp_dpr_for_resolution("4k", 1.5) == 1.5

    # 同一アスペクト比 (16:9 同士)
    assert is_same_aspect_ratio((1920, 1080), (2560, 1440)) is True
    assert is_same_aspect_ratio((1280, 720), (3840, 2160)) is True
    # 異なるアスペクト比 (16:9 と 16:10 / 3:4 / 9:16)
    assert is_same_aspect_ratio((1920, 1080), (1920, 1200)) is False
    assert is_same_aspect_ratio((1920, 1080), (1536, 2048)) is False
    assert is_same_aspect_ratio((1920, 1080), (1080, 1920)) is False


def test_app_path_helpers():
    base_dir = get_app_base_dir()
    bundle_dir = get_bundle_dir()
    assert base_dir.is_dir()
    assert bundle_dir.is_dir()
    assert CONFIG_FILE == base_dir / "config.json"
    assert resolve_app_path("output") == base_dir / "output"
    abs_sample = Path("C:/temp/sample.txt") if Path("C:/").exists() else Path("/tmp/sample.txt")
    assert resolve_app_path(abs_sample) == abs_sample
