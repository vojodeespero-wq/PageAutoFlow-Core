"""
PageAutoFlow ロギング共通モジュール
"""
import logging
from logging.handlers import RotatingFileHandler
import os
import sys

from kkocr.constants import LOG_DIR_NAME, LOG_FILE_NAME, get_app_base_dir

_INITIALIZED = False


def get_logger(name: str = "kkocr") -> logging.Logger:
    """
    指定されたモジュール名用のロガーを返す。
    初回呼び出し時に標準エラー出力および回転ファイルハンドラを設定する。
    """
    global _INITIALIZED
    logger = logging.getLogger(name)

    if not _INITIALIZED:
        level_str = os.environ.get("PAGEAUTOFLOW_LOG_LEVEL", "INFO").upper()
        level = getattr(logging, level_str, logging.INFO)

        formatter = logging.Formatter(
            "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%H:%M:%S",
        )

        root_logger = logging.getLogger("kkocr")
        root_logger.setLevel(level)
        root_logger.propagate = False

        # コンソール（標準エラー出力）ハンドラ
        stream_handler = logging.StreamHandler(sys.stderr)
        stream_handler.setLevel(level)
        stream_handler.setFormatter(formatter)
        root_logger.addHandler(stream_handler)

        # GUI単体exe (console=False) でも障害追跡できるようファイル出力を併用
        try:
            log_dir = get_app_base_dir() / LOG_DIR_NAME
            log_dir.mkdir(parents=True, exist_ok=True)
            file_handler = RotatingFileHandler(
                log_dir / LOG_FILE_NAME,
                maxBytes=2 * 1024 * 1024,
                backupCount=3,
                encoding="utf-8",
            )
            file_handler.setLevel(level)
            file_handler.setFormatter(
                logging.Formatter(
                    "[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
                    datefmt="%Y-%m-%d %H:%M:%S",
                )
            )
            root_logger.addHandler(file_handler)
        except Exception:
            # 読み取り専用環境等では標準エラー出力のみで継続
            pass

        _INITIALIZED = True

    return logger
