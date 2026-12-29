"""
設定モジュール (config.py) テスト
"""
import json
from pathlib import Path

from kkocr.config import (
    DEFAULT_CONFIG,
    clamp_flip_interval,
    is_smart_flip_interval,
    load_config,
    normalize_text_watermark_mode,
    save_config,
)


def test_default_config_keys():
    required_keys = [
        "ui_mode",
        "capture_mode",
        "virtual_browser",
        "browser_url",
        "resolution",
        "dpr",
        "auto_max_resolution",
        "auto_max_resolution_limit",
        "show_guide",
        "enable_ocr",
        "flip_key",
        "flip_interval",
        "flip_interval_jitter_pct",
        "max_pages",
        "auto_detect_end",
        "browser_restart_from_url",
        "output_markdown",
        "output_dir",
        "enable_traceability",
        "show_qr_stamp",
        "enable_pdf_protection",
        "custom_label",
        "text_watermark_mode",
        "clipboard_watermark",
    ]
    for key in required_keys:
        assert key in DEFAULT_CONFIG
    assert "custom_user_id" not in DEFAULT_CONFIG
    assert DEFAULT_CONFIG["ui_mode"] == "easy"
    assert DEFAULT_CONFIG["show_qr_stamp"] is False
    assert DEFAULT_CONFIG["enable_traceability"] is True
    assert DEFAULT_CONFIG["enable_pdf_protection"] is True
    assert DEFAULT_CONFIG["custom_label"] == ""
    assert DEFAULT_CONFIG["text_watermark_mode"] == "none"
    assert DEFAULT_CONFIG["clipboard_watermark"] is False
    assert DEFAULT_CONFIG["flip_interval_jitter_pct"] == 0


def test_config_roundtrip(tmp_path: Path, monkeypatch):
    test_cfg_path = tmp_path / "test_config.json"
    monkeypatch.setattr("kkocr.config.CONFIG_FILE", test_cfg_path)

    cfg = load_config()
    assert cfg["flip_key"] == DEFAULT_CONFIG["flip_key"]
    assert cfg["ui_mode"] == "easy"
    assert cfg["text_watermark_mode"] == "none"
    assert cfg["clipboard_watermark"] is False

    cfg["ui_mode"] = "expert"
    cfg["flip_key"] = "right"
    cfg["max_pages"] = 42
    cfg["flip_interval_jitter_pct"] = 25
    cfg["custom_label"] = "自宅PC用"
    cfg["text_watermark_mode"] = "tail"
    cfg["clipboard_watermark"] = True
    save_config(cfg)

    assert test_cfg_path.exists()

    loaded = load_config()
    assert loaded["ui_mode"] == "expert"
    assert loaded["flip_key"] == "right"
    assert loaded["max_pages"] == 42
    assert loaded["flip_interval_jitter_pct"] == 25
    assert loaded["custom_label"] == "自宅PC用"
    assert loaded["text_watermark_mode"] == "tail"
    assert loaded["clipboard_watermark"] is True
    assert loaded["browser_url"] == DEFAULT_CONFIG["browser_url"]


def test_load_config_normalizes_removed_and_legacy_settings(tmp_path: Path, monkeypatch):
    """廃止・旧v1設定が config.json に残っていても読み込み時に除去・正規化されること"""
    test_cfg_path = tmp_path / "legacy_config.json"
    test_cfg_path.write_text(
        json.dumps(
            {
                "auto_detect_end": False,
                "initial_preview_check": False,
                "auto_save_pdf": True,
                "auto_save_epub": True,
                "custom_user_id": "legacy@example.com",
                "text_watermark_mode": "invalid_mode",
                "clipboard_watermark": 0,
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr("kkocr.config.CONFIG_FILE", test_cfg_path)

    loaded = load_config()
    assert "custom_user_id" not in loaded
    assert loaded["text_watermark_mode"] == "none"
    assert loaded["clipboard_watermark"] is False
    assert loaded["auto_detect_end"] is True
    assert loaded["initial_preview_check"] is True
    assert loaded["auto_save_pdf"] is False
    assert loaded["auto_save_epub"] is False


def test_normalize_text_watermark_mode():
    assert normalize_text_watermark_mode("tail") == "tail"
    assert normalize_text_watermark_mode("TAIL") == "tail"
    assert normalize_text_watermark_mode("none") == "none"
    assert normalize_text_watermark_mode("") == "none"
    assert normalize_text_watermark_mode("paragraphs") == "none"


def test_clamp_and_smart_flip_interval():
    """めくり待機間隔の下限 0.0 正規化と 0秒時の描画検知最速めくり判定を検証する。"""
    assert clamp_flip_interval(0) == 0.0
    assert clamp_flip_interval("0") == 0.0
    assert clamp_flip_interval(-0.5) == 0.0
    assert clamp_flip_interval(0.8) == 0.8
    assert is_smart_flip_interval(0) is True
    assert is_smart_flip_interval(0.0) is True
    assert is_smart_flip_interval(-1.0) is True
    assert is_smart_flip_interval(0.1) is False
    assert is_smart_flip_interval(0.8) is False
