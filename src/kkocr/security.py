"""
PageAutoFlow - プライバシー保護型セキュリティ・トレーサビリティモジュール（v2）

PC名・OSユーザー名・ハードウェア固定IDなどの個人識別情報（PII）を一切出力に含めず、
Windows DPAPI で保護されたローカル秘密鍵（KeyStore）と HKDF-SHA256 導出サブ鍵、
ランダム nonce、および HMAC-SHA256 照合タグ（[PAF-v2]）を用いて、
完全ローカル環境での作成元照合と無断配布の抑止を支援する。
"""
import hashlib
import hmac
import io
import re
import secrets
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

import pypdf
from PIL import Image
import qrcode

from kkocr.keystore import (
    KeyStore,
    KeyStoreError,
    PURPOSE_TRACEABILITY_SIG,
    get_default_keystore,
)
from kkocr.logger import get_logger

logger = get_logger("kkocr.security")

# v2 トークン定数およびパーサ正規表現
PAF_V2_PREFIX = "[PAF-v2]"
PAF_V2_PATTERN = re.compile(
    r"\[PAF-v2\]\|DOC:(?P<doc_id>[0-9A-F]{8})"
    r"\|DATE:(?P<date>\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z)"
    r"\|NONCE:(?P<nonce>[0-9A-F]{16})"
    r"(?:\|LABEL:(?P<label>[^|\[\]\r\n\x00-\x1F\x7F]{1,32}))?"
    r"\|TAG:(?P<tag>[0-9A-F]{24})"
)

# 任意ラベルの制約
MAX_CUSTOM_LABEL_CHARS = 32
MAX_CUSTOM_LABEL_BYTES = 96

# ゼロ幅文字の定義（ステガノグラフィ用）
_ZW_0 = "\u200B"  # ゼロ幅スペース (Zero-Width Space) -> '0'
_ZW_1 = "\u200C"  # ゼロ幅非接合子 (Zero-Width Non-Joiner) -> '1'
_ZW_SEP = "\u200D"  # ゼロ幅接合子 (Zero-Width Joiner) -> 区切り・マーカー


def sanitize_custom_label(raw: Any) -> str:
    """
    ユーザー任意のラベル文字列を安全化する。
    前後空白トリム → Unicode 制御文字（Cc/Cf：改行・タブ・ゼロ幅文字含む）除去
    → 区切り文字（| [ ]）除去 → 最大32文字かつ UTF-8 96バイト以内で切り詰めを行う。
    """
    if raw is None:
        return ""
    text = str(raw).strip()
    if not text:
        return ""

    cleaned_chars: list[str] = []
    for ch in text:
        if ch in ("|", "[", "]"):
            continue
        cat = unicodedata.category(ch)
        if cat in ("Cc", "Cf"):
            continue
        cleaned_chars.append(ch)

    cleaned = "".join(cleaned_chars).strip()
    if not cleaned:
        return ""

    # 32文字かつ UTF-8 96バイト境界を安全に維持して切り詰める
    result_chars: list[str] = []
    byte_len = 0
    for ch in cleaned:
        if len(result_chars) >= MAX_CUSTOM_LABEL_CHARS:
            break
        ch_bytes = len(ch.encode("utf-8"))
        if byte_len + ch_bytes > MAX_CUSTOM_LABEL_BYTES:
            break
        result_chars.append(ch)
        byte_len += ch_bytes

    return "".join(result_chars).strip()


def compute_v2_tag(
    doc_id: str,
    date_str: str,
    nonce: str,
    label: str,
    sig_key: bytes,
) -> str:
    """正規化入力から 96-bit（24桁HEX）の HMAC-SHA256 照合タグを計算する。"""
    canonical = f"PAF-v2|{doc_id}|{date_str}|{nonce}|{label}".encode("utf-8")
    return hmac.new(sig_key, canonical, hashlib.sha256).hexdigest().upper()[:24]


def generate_traceability_token(
    custom_label: str = "",
    keystore: Optional[KeyStore] = None,
    *,
    doc_id: Optional[str] = None,
    timestamp: Optional[datetime] = None,
) -> Dict[str, str]:
    """
    v2 プライバシー保護型トレーサビリティトークンを生成する。
    PII（PC名・ユーザー名・端末固定ID）は一切含めず、ランダム DOC/NONCE と
    KeyStore 導出 HMAC サブ鍵による TAG を付与する。
    """
    ks = keystore if keystore is not None else get_default_keystore()
    k_sig = ks.derive_subkey(PURPOSE_TRACEABILITY_SIG)

    if doc_id is not None:
        norm_doc = str(doc_id).strip().upper()
        if not re.fullmatch(r"[0-9A-F]{8}", norm_doc):
            raise ValueError("doc_id は 8 桁の16進数文字列で指定してください")
        doc = norm_doc
    else:
        doc = secrets.token_hex(4).upper()

    nonce = secrets.token_hex(8).upper()
    ts = timestamp if timestamp is not None else datetime.now(timezone.utc)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=timezone.utc)
    else:
        ts = ts.astimezone(timezone.utc)
    date_str = ts.strftime("%Y-%m-%dT%H:%M:%SZ")

    label = sanitize_custom_label(custom_label)
    tag = compute_v2_tag(doc, date_str, nonce, label, k_sig)

    parts = [
        PAF_V2_PREFIX,
        f"DOC:{doc}",
        f"DATE:{date_str}",
        f"NONCE:{nonce}",
    ]
    if label:
        parts.append(f"LABEL:{label}")
    parts.append(f"TAG:{tag}")
    payload = "|".join(parts)

    return {
        "doc_id": doc,
        "date": date_str,
        "nonce": nonce,
        "label": label,
        "tag": tag,
        "payload": payload,
    }


def parse_traceability_token(text: str) -> Optional[Dict[str, str]]:
    """
    任意文字列から [PAF-v2] トークンを抽出し、各フィールドの辞書を返す。
    見つからない場合は None を返す。
    """
    if not text:
        return None
    match = PAF_V2_PATTERN.search(text)
    if not match:
        return None
    return {
        "doc_id": match.group("doc_id"),
        "date": match.group("date"),
        "nonce": match.group("nonce"),
        "label": match.group("label") or "",
        "tag": match.group("tag"),
        "payload": match.group(0),
    }


def verify_traceability_payload(
    payload: str,
    keystore: Optional[KeyStore] = None,
) -> Dict[str, Any]:
    """
    埋め込まれた [PAF-v2] トレーサビリティ・ペイロード文字列を現在の KeyStore 鍵で検証する。
    """
    res: Dict[str, Any] = {
        "valid": False,
        "doc_id": "",
        "date": "",
        "nonce": "",
        "label": "",
        "tag": "",
        "key_fingerprint": "",
        "error": None,
    }

    parsed = parse_traceability_token(payload)
    if not parsed:
        res["error"] = "有効な [PAF-v2] トレーサビリティトークンが見つかりません"
        return res

    res["doc_id"] = parsed["doc_id"]
    res["date"] = parsed["date"]
    res["nonce"] = parsed["nonce"]
    res["label"] = parsed["label"]
    res["tag"] = parsed["tag"]

    ks = keystore if keystore is not None else get_default_keystore()
    try:
        k_sig = ks.derive_subkey(PURPOSE_TRACEABILITY_SIG)
        res["key_fingerprint"] = ks.get_key_fingerprint()
    except KeyStoreError as e:
        res["error"] = f"照合鍵の読み込みに失敗しました: {e}"
        return res

    expected_tag = compute_v2_tag(
        parsed["doc_id"],
        parsed["date"],
        parsed["nonce"],
        parsed["label"],
        k_sig,
    )
    if hmac.compare_digest(parsed["tag"], expected_tag):
        res["valid"] = True
    else:
        res["error"] = (
            "照合タグ（TAG）が現在の照合鍵と一致しません（別PCで作成されたか改変された可能性があります）"
        )

    return res


def generate_qr_image(payload: str, box_size: int = 3, border: int = 1) -> Image.Image:
    """
    指定ペイロード文字列から PIL Image 形式の QR コード画像を生成する。
    """
    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_M,
        box_size=box_size,
        border=border,
    )
    qr.add_data(payload)
    qr.make(fit=True)
    img = qr.make_image(fill_color="black", back_color="white").convert("RGB")
    return img


def _ensure_label_cid_font() -> str:
    """非 ASCII ラベル描画用に日本語 CID フォント（HeiseiKakuGo-W5）を登録してフォント名を返す。"""
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.cidfonts import UnicodeCIDFont

    font_name = "HeiseiKakuGo-W5"
    if font_name not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(font_name, isVertical=False))
    return font_name


def draw_pdf_traceability_stamp(
    canvas_obj: Any,
    page_w: float,
    page_h: float,
    token_info: Dict[str, str],
) -> None:
    """
    ReportLab Canvas の右下隅に、QRコードおよび v2 トレーサビリティ識別スタンプを描画する。
    PC名や端末ID（DEV）は表示せず、Personal Use Only・DOC・任意 LABEL のみを表示する。
    """
    from reportlab.lib.utils import ImageReader

    canvas_obj.saveState()
    try:
        min_dim = min(page_w, page_h)
        qr_size = max(52.0, min_dim * 0.085)
        qr_size = min(qr_size, 110.0)

        qr_img = generate_qr_image(token_info["payload"], box_size=3, border=1)
        buf = io.BytesIO()
        qr_img.save(buf, format="PNG")
        buf.seek(0)
        ir = ImageReader(buf)

        font_name = "Helvetica"
        font_bold = "Helvetica-Bold"
        font_size = max(5.0, qr_size * 0.09)
        font_size_title = max(6.0, font_size * 1.15)
        line_height = font_size * 1.30

        margin_x = max(10.0, page_w * 0.015)
        margin_y = max(8.0, page_h * 0.012)

        t_line1 = "Personal Use Only"
        t_line2 = f"DOC: {token_info.get('doc_id', '')}"
        label_val = sanitize_custom_label(token_info.get("label", ""))
        lines: list[tuple[str, str, float]] = [
            (t_line1, font_bold, font_size_title),
            (t_line2, font_name, font_size),
        ]
        if label_val:
            t_line3 = f"LABEL: {label_val}"
            label_font = font_name if label_val.isascii() else _ensure_label_cid_font()
            lines.append((t_line3, label_font, font_size))

        text_w = max(canvas_obj.stringWidth(txt, fname, fsize) for txt, fname, fsize in lines)
        total_w = text_w + 6.0 + qr_size + 8.0
        total_h = max(qr_size, line_height * len(lines)) + 6.0

        stamp_x = page_w - margin_x - total_w
        stamp_y = margin_y

        # 1. 背景の半透明白矩形（コントラスト確保）
        if hasattr(canvas_obj, "setFillAlpha"):
            canvas_obj.setFillAlpha(0.68)
        canvas_obj.setFillColorRGB(1.0, 1.0, 1.0)
        canvas_obj.rect(stamp_x, stamp_y, total_w, total_h, fill=1, stroke=0)

        # 2. QRコード描画
        if hasattr(canvas_obj, "setFillAlpha"):
            canvas_obj.setFillAlpha(0.88)
        qr_x = stamp_x + total_w - qr_size - 4.0
        qr_y = stamp_y + (total_h - qr_size) * 0.5
        canvas_obj.drawImage(ir, qr_x, qr_y, width=qr_size, height=qr_size)

        # 3. テキスト描画
        if hasattr(canvas_obj, "setFillAlpha"):
            canvas_obj.setFillAlpha(0.80)
        canvas_obj.setFillColorRGB(0.15, 0.15, 0.15)

        text_x = stamp_x + 4.0
        base_y = stamp_y + (total_h - line_height * len(lines)) * 0.5
        for idx, (txt, fname, fsize) in enumerate(reversed(lines)):
            canvas_obj.setFont(fname, fsize)
            canvas_obj.drawString(text_x, base_y + line_height * idx, txt)
    finally:
        canvas_obj.restoreState()


def apply_pdf_protection(
    pdf_path: str,
    owner_password: Optional[str] = None,
    allow_print: bool = True,
    allow_copy: bool = True,
) -> None:
    """
    生成された PDF に対して、pypdf を用いて権限パスワード（Owner Password）を設定する。
    Owner Password 未指定時は文書ごとに使い捨て乱数（secrets.token_urlsafe(24)）を生成し、
    閲覧パスワード（user_password）は空文字のため通常閲覧を妨げない。
    """
    path = Path(pdf_path)
    if not path.is_file():
        raise FileNotFoundError(f"PDFファイルが見つかりません: {pdf_path}")

    if not owner_password:
        # 端末情報や固定ソルトに依存しない、文書ごとの使い捨てランダムパスワード
        owner_password = secrets.token_urlsafe(24)

    perms = 0
    if allow_print:
        perms |= int(pypdf.constants.UserAccessPermissions.PRINT)
    if allow_copy:
        perms |= int(pypdf.constants.UserAccessPermissions.EXTRACT)
        perms |= int(pypdf.constants.UserAccessPermissions.EXTRACT_TEXT_AND_GRAPHICS)

    reader = pypdf.PdfReader(str(path))
    writer = pypdf.PdfWriter()
    writer.clone_document_from_reader(reader)
    if reader.metadata:
        writer.add_metadata(reader.metadata)

    writer.encrypt(
        user_password="",
        owner_password=owner_password,
        permissions_flag=pypdf.constants.UserAccessPermissions(perms),
        algorithm="AES-256",
    )

    temp_out = path.with_suffix(".tmp.pdf")
    try:
        with open(temp_out, "wb") as f:
            writer.write(f)
        temp_out.replace(path)
        logger.info("PDF権限暗号化（編集ロック）を適用しました: %s", path.name)
    except Exception as e:
        if temp_out.is_file():
            try:
                temp_out.unlink()
            except OSError as unlink_err:
                logger.debug("一時PDF削除スキップ (%s): %s", temp_out, unlink_err)
        raise e


def _create_zw_sequence(secret_token: str) -> str:
    """秘密トークン文字列をゼロ幅不可視文字シーケンスにエンコードする"""
    token_bytes = secret_token.encode("utf-8")
    bits = "".join(f"{b:08b}" for b in token_bytes)
    return _ZW_SEP + "".join(_ZW_1 if bit == "1" else _ZW_0 for bit in bits) + _ZW_SEP


def encode_zero_width_steganography(text: str, secret_token: str) -> str:
    """
    テキスト末尾1箇所にゼロ幅不可視文字（\\u200B=0, \\u200C=1, \\u200D=境界）で
    トレーサビリティトークンを単一埋め込みする。
    Markdown のテーブル・画像・コードブロック・HTML table 末尾へ直結して構造を壊さないよう、
    該当行で終わる場合は改行を挟んで末尾に付加する。
    """
    if not text or not secret_token:
        return text

    zw_sequence = _create_zw_sequence(secret_token)
    if text.endswith("\n"):
        return text + zw_sequence

    last_non_empty = next(
        (ln.strip() for ln in reversed(text.splitlines()) if ln.strip()), ""
    )
    if (
        re.search(r"</table\s*>$", last_non_empty, re.IGNORECASE)
        or last_non_empty.startswith("|")
        or last_non_empty.startswith("![")
        or last_non_empty.startswith("```")
    ):
        return text + "\n" + zw_sequence

    return text + zw_sequence


def decode_zero_width_steganography(text: str) -> Optional[str]:
    """
    テキスト中からゼロ幅不可視文字で埋め込まれた [PAF-v2] トークンを抽出・復元する。
    """
    if not text:
        return None

    pattern = re.compile(f"{_ZW_SEP}([{_ZW_0}{_ZW_1}]+){_ZW_SEP}")
    for match in pattern.finditer(text):
        zw_bits = match.group(1)
        bit_str = "".join("1" if ch == _ZW_1 else "0" for ch in zw_bits)

        if len(bit_str) % 8 != 0:
            continue

        byte_arr = bytearray()
        for i in range(0, len(bit_str), 8):
            byte_arr.append(int(bit_str[i : i + 8], 2))

        try:
            decoded = byte_arr.decode("utf-8")
            if parse_traceability_token(decoded) is not None:
                return decoded
        except Exception:
            continue

    return None
