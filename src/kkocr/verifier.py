"""
PageAutoFlow - プライバシー保護型トレーサビリティ検証モジュール（v2・完全ローカル）

PDF・EPUB・Markdown・テキストファイルをローカル環境で解析し、
埋め込まれた QRコード・メタデータ・不可視テキスト・ゼロ幅ステガノグラフィから
[PAF-v2] トークンを検出し、現在の KeyStore の照合鍵と一致するかを判定する。
"""
import html
import io
import zipfile
from enum import Enum
from pathlib import Path
from typing import Any, Dict, List, Optional

import cv2
import numpy as np
from PIL import Image
import pypdf
import pypdfium2

from kkocr.i18n import t
from kkocr.keystore import KeyStore, KeyStoreError, get_default_keystore
from kkocr.logger import get_logger
from kkocr.security import (
    PAF_V2_PATTERN,
    decode_zero_width_steganography,
    verify_traceability_payload,
)

logger = get_logger("kkocr.verifier")


class VerificationStatus(str, Enum):
    """検証結果ステータス"""

    VALID_OWN_KEY = "valid_own_key"  # 現PCの照合鍵と一致
    FOREIGN_OR_TAMPERED = "foreign_or_tampered"  # v2トークン検出・現鍵と不一致（別PC作成または改変）
    NO_TOKEN = "no_token"  # トークン未検出
    FILE_ERROR = "file_error"  # ファイル不在・読込エラー


def _make_base_result(
    *,
    file_path: Optional[str],
    file_name: str,
    fmt: str,
) -> Dict[str, Any]:
    """検証結果辞書の共通ひな形を生成する。"""
    return {
        "file_path": file_path,
        "file_name": file_name,
        "format": fmt,
        "status": VerificationStatus.NO_TOKEN,
        "valid": False,
        "doc_id": None,
        "date": None,
        "nonce": None,
        "label": None,
        "tag": None,
        "payload": None,
        "detected_via": [],
        "key_fingerprint": None,
        "is_encrypted": False,
        "has_protection": False,
        "error": None,
    }


def _append_detected_via(res: Dict[str, Any], label: str) -> None:
    """検出ルートを重複なく追記する。"""
    via: List[str] = res["detected_via"]
    if label not in via:
        via.append(label)


def _decode_qr_from_cv2_image(cv_img: np.ndarray) -> List[str]:
    """OpenCV 画像から QR コードを検出してデコード文字列のリストを返す"""
    results: List[str] = []
    try:
        detector = cv2.QRCodeDetector()
        data, _, _ = detector.detectAndDecode(cv_img)
        if data:
            results.append(data)
        else:
            retval, decoded_info, _, _ = detector.detectAndDecodeMulti(cv_img)
            if retval and decoded_info:
                for text in decoded_info:
                    if text and text not in results:
                        results.append(text)
    except Exception as e:
        logger.debug("QRデコード例外: %s", e)
    return results


def _safe_existing_fingerprint(ks: KeyStore) -> Optional[str]:
    """既存の照合鍵が存在する場合のみフィンガープリントを取得する（未作成時の副作用回避）。"""
    if not ks.exists():
        return None
    try:
        return ks.get_key_fingerprint()
    except KeyStoreError:
        return None


def _apply_payload_verification(
    res: Dict[str, Any],
    found_payloads: List[str],
    not_found_message: str,
    keystore: Optional[KeyStore] = None,
) -> Dict[str, Any]:
    """検出されたペイロード群を現在の KeyStore 鍵で検証し、結果辞書へ反映する。"""
    ks = keystore if keystore is not None else get_default_keystore()

    if not found_payloads:
        res["status"] = VerificationStatus.NO_TOKEN
        res["valid"] = False
        res["key_fingerprint"] = _safe_existing_fingerprint(ks)
        res["error"] = not_found_message
        return res

    best_ver: Optional[Dict[str, Any]] = None
    best_payload: Optional[str] = None
    for raw_p in found_payloads:
        ver = verify_traceability_payload(raw_p, keystore=ks)
        if ver["valid"]:
            best_ver = ver
            best_payload = raw_p
            break

    if best_ver is not None and best_payload is not None:
        res["status"] = VerificationStatus.VALID_OWN_KEY
        res["valid"] = True
        res["doc_id"] = best_ver["doc_id"]
        res["date"] = best_ver["date"]
        res["nonce"] = best_ver["nonce"]
        res["label"] = best_ver["label"]
        res["tag"] = best_ver["tag"]
        res["payload"] = best_payload
        res["key_fingerprint"] = best_ver["key_fingerprint"]
        res["error"] = None
        return res

    first_ver = verify_traceability_payload(found_payloads[0], keystore=ks)
    res["status"] = VerificationStatus.FOREIGN_OR_TAMPERED
    res["valid"] = False
    res["doc_id"] = first_ver.get("doc_id") or None
    res["date"] = first_ver.get("date") or None
    res["nonce"] = first_ver.get("nonce") or None
    res["label"] = first_ver.get("label") if first_ver.get("doc_id") else None
    res["tag"] = first_ver.get("tag") or None
    res["payload"] = found_payloads[0]
    res["key_fingerprint"] = first_ver.get("key_fingerprint") or None
    res["error"] = first_ver.get("error") or t("ver.sig_mismatch")
    return res


def verify_pdf(
    pdf_path: str,
    keystore: Optional[KeyStore] = None,
) -> Dict[str, Any]:
    """
    PDF ファイルの [PAF-v2] トレーサビリティおよび暗号化保護状態を完全オフラインで検証する。
    """
    path = Path(pdf_path)
    res = _make_base_result(
        file_path=str(path.resolve()),
        file_name=path.name,
        fmt="PDF",
    )

    if not path.is_file():
        res["status"] = VerificationStatus.FILE_ERROR
        res["error"] = t("ver.not_found", path=pdf_path)
        return res

    found_payloads: List[str] = []
    pypdf_ok = False
    pypdfium_ok = False
    read_error: Optional[Exception] = None

    # 1. pypdf による暗号化状態・メタデータ・テキスト層の検証
    try:
        reader = pypdf.PdfReader(str(path))
        res["is_encrypted"] = reader.is_encrypted
        if reader.is_encrypted:
            res["has_protection"] = True
            try:
                reader.decrypt("")
            except Exception as e:
                logger.debug("空パスワードでのPDF復号スキップ: %s", e)

        _ = len(reader.pages)
        pypdf_ok = True

        if reader.metadata:
            meta_str = " ".join(str(v) for v in reader.metadata.values())
            for match in PAF_V2_PATTERN.finditer(meta_str):
                found_payloads.append(match.group(0))
                _append_detected_via(res, t("ver.pdf_meta"))

        for p_idx, page in enumerate(reader.pages):
            try:
                txt = page.extract_text() or ""
                zw_token = decode_zero_width_steganography(txt)
                if zw_token:
                    found_payloads.append(zw_token)
                    _append_detected_via(res, t("ver.pdf_trans_layer", p=p_idx + 1))

                for match in PAF_V2_PATTERN.finditer(txt):
                    found_payloads.append(match.group(0))
                    _append_detected_via(res, t("ver.pdf_text_layer", p=p_idx + 1))
            except Exception as e:
                logger.debug("PDFテキスト層検証スキップ (p.%d): %s", p_idx + 1, e)
    except Exception as e:
        read_error = e
        logger.warning("pypdf 解析警告: %s", e)

    # 2. pypdfium2 によるページレンダリング画像からの QR コード検出
    pdf_doc = None
    try:
        pdf_doc = pypdfium2.PdfDocument(str(path))
        total_p = len(pdf_doc)
        pypdfium_ok = True
        pages_to_scan = [0]
        if total_p > 1:
            pages_to_scan.append(total_p - 1)
        if total_p > 2 and 1 not in pages_to_scan:
            pages_to_scan.append(1)

        for p_idx in pages_to_scan:
            page = pdf_doc.get_page(p_idx)
            pil_image = page.render(scale=3.0).to_pil()
            cv_img = cv2.cvtColor(np.array(pil_image), cv2.COLOR_RGB2BGR)

            for qr_t in _decode_qr_from_cv2_image(cv_img):
                qr_match = PAF_V2_PATTERN.search(qr_t)
                if qr_match:
                    found_payloads.append(qr_match.group(0))
                    _append_detected_via(res, t("ver.pdf_qr", p=p_idx + 1))
    except Exception as e:
        if read_error is None:
            read_error = e
        logger.debug("pypdfium2 QRスキャン例外: %s", e)
    finally:
        if pdf_doc is not None:
            try:
                pdf_doc.close()
            except Exception as e:
                logger.debug("pypdfium2 クローズ例外: %s", e)

    if not pypdf_ok and not pypdfium_ok:
        res["status"] = VerificationStatus.FILE_ERROR
        res["error"] = t("ver.read_err", err=read_error)
        return res

    return _apply_payload_verification(
        res,
        found_payloads,
        t("ver.no_trace_pdf"),
        keystore=keystore,
    )


def verify_epub(
    epub_path: str,
    keystore: Optional[KeyStore] = None,
) -> Dict[str, Any]:
    """
    EPUB ファイルの [PAF-v2] トレーサビリティを完全オフラインで検証する。
    """
    path = Path(epub_path)
    res = _make_base_result(
        file_path=str(path.resolve()),
        file_name=path.name,
        fmt="EPUB",
    )

    if not path.is_file():
        res["status"] = VerificationStatus.FILE_ERROR
        res["error"] = t("ver.not_found", path=epub_path)
        return res

    found_payloads: List[str] = []

    try:
        with zipfile.ZipFile(str(path), "r") as zf:
            namelist = zf.namelist()

            # 1. XHTML テキスト内のゼロ幅不可視文字および平文トークンの探索
            xhtml_files = [
                n for n in namelist if n.lower().endswith((".xhtml", ".html", ".htm"))
            ]
            for xf in xhtml_files:
                try:
                    content = zf.read(xf).decode("utf-8", errors="ignore")
                    zw_token = decode_zero_width_steganography(content)
                    if zw_token:
                        found_payloads.append(zw_token)
                        _append_detected_via(res, t("ver.epub_zw", name=xf))

                    unescaped = html.unescape(content)
                    for match in PAF_V2_PATTERN.finditer(unescaped):
                        found_payloads.append(match.group(0))
                        _append_detected_via(res, t("ver.epub_text", name=xf))
                except Exception as e:
                    logger.debug("EPUB XHTML検証スキップ (%s): %s", xf, e)

            # 2. content.opf パッケージメタデータの探索
            opf_files = [n for n in namelist if n.lower().endswith(".opf")]
            for of in opf_files:
                try:
                    opf_text = html.unescape(zf.read(of).decode("utf-8", errors="ignore"))
                    for match in PAF_V2_PATTERN.finditer(opf_text):
                        found_payloads.append(match.group(0))
                        _append_detected_via(res, t("ver.epub_opf", name=of))
                except Exception as e:
                    logger.debug("EPUB OPF検証スキップ (%s): %s", of, e)

            # 3. 内部画像の QR コード検出（最大3枚スキャン）
            img_files = [
                n
                for n in namelist
                if n.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))
            ]
            for im_name in img_files[:3]:
                try:
                    im_data = zf.read(im_name)
                    im_pil = Image.open(io.BytesIO(im_data))
                    cv_img = cv2.cvtColor(
                        np.array(im_pil.convert("RGB")), cv2.COLOR_RGB2BGR
                    )
                    for qr_t in _decode_qr_from_cv2_image(cv_img):
                        qr_match = PAF_V2_PATTERN.search(qr_t)
                        if qr_match:
                            found_payloads.append(qr_match.group(0))
                            _append_detected_via(res, t("ver.epub_qr", name=im_name))
                except Exception as e:
                    logger.debug("EPUB画像QR検証スキップ (%s): %s", im_name, e)
    except Exception as e:
        res["status"] = VerificationStatus.FILE_ERROR
        res["error"] = t("ver.epub_err", err=e)
        return res

    return _apply_payload_verification(
        res,
        found_payloads,
        t("ver.no_trace_epub"),
        keystore=keystore,
    )


def verify_text(
    text: str,
    source_label: Optional[str] = None,
    keystore: Optional[KeyStore] = None,
) -> Dict[str, Any]:
    """
    任意のテキスト（クリップボード文字列や Markdown / TXT 本文）を解析し、
    ゼロ幅不可視文字または平文 [PAF-v2] トークンを検証する。
    """
    label = source_label if source_label is not None else t("ver.text_label")
    res = _make_base_result(
        file_path=None,
        file_name=label,
        fmt="TEXT/MD",
    )

    if not text:
        ks = keystore if keystore is not None else get_default_keystore()
        res["status"] = VerificationStatus.NO_TOKEN
        res["key_fingerprint"] = _safe_existing_fingerprint(ks)
        res["error"] = t("ver.empty_text")
        return res

    found_payloads: List[str] = []

    zw_token = decode_zero_width_steganography(text)
    if zw_token:
        found_payloads.append(zw_token)
        _append_detected_via(res, t("ver.zw_stego"))

    for match in PAF_V2_PATTERN.finditer(text):
        found_payloads.append(match.group(0))
        _append_detected_via(res, t("ver.text_sig"))

    return _apply_payload_verification(
        res,
        found_payloads,
        t("ver.no_trace_text"),
        keystore=keystore,
    )


def verify_file(
    file_path: str,
    keystore: Optional[KeyStore] = None,
) -> Dict[str, Any]:
    """
    ファイル拡張子に応じて PDF / EPUB / Markdown / テキストのトレーサビリティを自動検証する。
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix == ".pdf":
        return verify_pdf(file_path, keystore=keystore)
    if suffix == ".epub":
        return verify_epub(file_path, keystore=keystore)
    if suffix in (".md", ".markdown", ".txt"):
        fmt_label = "Markdown" if suffix in (".md", ".markdown") else "Text"
        if not path.is_file():
            res = _make_base_result(
                file_path=str(path.resolve()),
                file_name=path.name,
                fmt=fmt_label,
            )
            res["status"] = VerificationStatus.FILE_ERROR
            res["error"] = t("ver.not_found", path=file_path)
            return res

        try:
            content = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            try:
                content = path.read_text(encoding="cp932")
            except Exception as e:
                res = _make_base_result(
                    file_path=str(path.resolve()),
                    file_name=path.name,
                    fmt=fmt_label,
                )
                res["status"] = VerificationStatus.FILE_ERROR
                res["error"] = t("ver.read_err", err=e)
                return res
        except Exception as e:
            res = _make_base_result(
                file_path=str(path.resolve()),
                file_name=path.name,
                fmt=fmt_label,
            )
            res["status"] = VerificationStatus.FILE_ERROR
            res["error"] = t("ver.read_err", err=e)
            return res

        res = verify_text(content, source_label=path.name, keystore=keystore)
        res["file_path"] = str(path.resolve())
        res["format"] = fmt_label
        return res

    res = _make_base_result(
        file_path=str(path.resolve()),
        file_name=path.name,
        fmt=suffix,
    )
    res["status"] = VerificationStatus.FILE_ERROR
    res["error"] = t("ver.unsupported_fmt", ext=suffix)
    return res
