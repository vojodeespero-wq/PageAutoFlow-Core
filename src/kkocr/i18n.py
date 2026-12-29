"""
PageAutoFlow 多言語化（i18n）管理モジュール
"""
from typing import Any, Dict, List, Optional, Tuple

from kkocr.config import normalize_language
from kkocr.locales.en import EN_TEXTS
from kkocr.locales.ja import JA_TEXTS

LANGUAGE_MAP: Tuple[Tuple[str, str], ...] = (
    ("ja", "日本語"),
    ("en", "English"),
)
LANGUAGE_OPTIONS: List[str] = [label for _, label in LANGUAGE_MAP]

_TRANSLATIONS: Dict[str, Dict[str, str]] = {
    "ja": JA_TEXTS,
    "en": EN_TEXTS,
}

_current_language: str = "ja"


def get_language() -> str:
    """現在選択されているUI言語コード ('ja' または 'en') を返す。"""
    return _current_language


def set_language(lang: Any) -> str:
    """UI言語コード ('ja' または 'en') を設定し、正規化後の値を返す。"""
    global _current_language
    _current_language = normalize_language(lang)
    return _current_language


def format_language_label(lang: Any) -> str:
    """言語コード ('ja'/'en') をUI表示ラベルへ変換する。"""
    code = normalize_language(lang)
    return dict(LANGUAGE_MAP).get(code, "日本語")


def resolve_language_key(label: Any) -> str:
    """UI表示ラベルから言語コード ('ja'/'en') を返す。"""
    return normalize_language(label)


def t(_key: str, /, lang: Optional[str] = None, **kwargs: Any) -> str:
    """翻訳キーに対応する現在言語の文字列を返す（未定義時は日本語→キー名へフォールバック）。"""
    target_lang = normalize_language(lang) if lang is not None else _current_language
    table = _TRANSLATIONS.get(target_lang, JA_TEXTS)
    text = table.get(_key)
    if text is None:
        text = JA_TEXTS.get(_key, _key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text
