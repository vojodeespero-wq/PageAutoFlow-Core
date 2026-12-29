"""
PageAutoFlow - セキュリティ・トレーサビリティ（v2）単体テスト
"""
import os
from pathlib import Path
from PIL import Image
import pypdf
from reportlab.pdfgen import canvas

import kkocr.security as security_mod
from kkocr.keystore import InMemoryProtector, KeyStore
from kkocr.security import (
    PAF_V2_PREFIX,
    apply_pdf_protection,
    decode_zero_width_steganography,
    draw_pdf_traceability_stamp,
    encode_zero_width_steganography,
    generate_qr_image,
    generate_traceability_token,
    parse_traceability_token,
    sanitize_custom_label,
    verify_traceability_payload,
)


def _make_ks(tmp_path: Path, name: str = "ks.bin") -> KeyStore:
    return KeyStore(path=tmp_path / name, protector=InMemoryProtector())


def test_v1_symbols_completely_removed() -> None:
    """旧 v1 関数・定数が security モジュールから完全に撤去されていること"""
    removed_names = [
        "_INTERNAL_SECRET_SALT",
        "get_machine_guid",
        "get_volume_serial",
        "get_mac_address",
        "get_device_fingerprint",
        "get_device_raw_components",
        "compute_signature",
        "encode_zero_width_steganography_paragraphs",
    ]
    for name in removed_names:
        assert not hasattr(security_mod, name), f"旧シンボル {name} が残存しています"


def test_sanitize_custom_label() -> None:
    """任意ラベルが空白トリム・制御文字/区切り文字除去・32文字/96バイト制限されること"""
    assert sanitize_custom_label("  my-label  ") == "my-label"
    assert sanitize_custom_label("a|b[c]d\n\t\u200be") == "abcde"
    assert sanitize_custom_label("") == ""
    assert sanitize_custom_label(None) == ""

    # ASCII 32文字上限
    long_ascii = "A" * 50
    res_ascii = sanitize_custom_label(long_ascii)
    assert len(res_ascii) == 32

    # マルチバイト（絵文字: 4バイト）は96バイト以内（最大24文字）で安全に切り詰められる
    long_emoji = "📘" * 30
    res_emoji = sanitize_custom_label(long_emoji)
    assert len(res_emoji.encode("utf-8")) <= 96
    assert len(res_emoji) == 24

    # 日本語（3バイト文字）は32文字 = 96バイトで収まる
    long_jp = "あ" * 40
    res_jp = sanitize_custom_label(long_jp)
    assert len(res_jp) == 32
    assert len(res_jp.encode("utf-8")) == 96


def test_generate_parse_and_verify_v2_token(tmp_path: Path) -> None:
    """v2 トークンの生成・パース・検証と PII 非含有の検証"""
    ks = _make_ks(tmp_path, "own.bin")
    other_ks = _make_ks(tmp_path, "other.bin")

    tok = generate_traceability_token(custom_label="自宅PC|読書用\n", keystore=ks)
    payload = tok["payload"]

    assert payload.startswith(PAF_V2_PREFIX)
    assert len(tok["doc_id"]) == 8
    assert len(tok["nonce"]) == 16
    assert len(tok["tag"]) == 24
    assert tok["label"] == "自宅PC読書用"
    assert "DEV:" not in payload
    assert "HOST:" not in payload
    assert "USER:" not in payload

    comp_name = os.environ.get("COMPUTERNAME", "")
    if comp_name:
        assert comp_name not in payload

    parsed = parse_traceability_token(f"prefix text {payload} suffix text")
    assert parsed is not None
    assert parsed["doc_id"] == tok["doc_id"]
    assert parsed["nonce"] == tok["nonce"]
    assert parsed["label"] == "自宅PC読書用"
    assert parsed["tag"] == tok["tag"]

    # ラベルなし生成時は LABEL: 自体を省略
    tok_no_label = generate_traceability_token(custom_label="", keystore=ks)
    assert "|LABEL:" not in tok_no_label["payload"]
    parsed_no_label = parse_traceability_token(tok_no_label["payload"])
    assert parsed_no_label is not None
    assert parsed_no_label["label"] == ""

    # 同一鍵で検証成功
    ver_ok = verify_traceability_payload(payload, keystore=ks)
    assert ver_ok["valid"] is True
    assert ver_ok["key_fingerprint"] == ks.get_key_fingerprint()
    assert ver_ok["error"] is None

    # 別鍵では不一致
    ver_other = verify_traceability_payload(payload, keystore=other_ks)
    assert ver_other["valid"] is False
    assert ver_other["error"] is not None


def test_tamper_detection_v2(tmp_path: Path) -> None:
    """v2 トークンの各フィールド改ざんを検知できること"""
    ks = _make_ks(tmp_path)
    tok = generate_traceability_token(custom_label="notes", keystore=ks)
    payload = tok["payload"]

    # DATE 改ざん
    res1 = verify_traceability_payload(
        payload.replace(tok["date"], "2000-01-01T00:00:00Z"), keystore=ks
    )
    assert res1["valid"] is False

    # NONCE 改ざん
    fake_nonce = "0" * 16 if tok["nonce"] != "0" * 16 else "F" * 16
    res2 = verify_traceability_payload(
        payload.replace(tok["nonce"], fake_nonce), keystore=ks
    )
    assert res2["valid"] is False

    # LABEL 改ざん
    res3 = verify_traceability_payload(
        payload.replace("LABEL:notes", "LABEL:other"), keystore=ks
    )
    assert res3["valid"] is False

    # TAG 改ざん
    fake_tag = "A" * 24 if tok["tag"] != "A" * 24 else "B" * 24
    res4 = verify_traceability_payload(
        payload.replace(tok["tag"], fake_tag), keystore=ks
    )
    assert res4["valid"] is False

    # 不正文字列
    assert parse_traceability_token("invalid token string") is None
    res5 = verify_traceability_payload("invalid token string", keystore=ks)
    assert res5["valid"] is False


def test_zero_width_steganography_single_tail(tmp_path: Path) -> None:
    """ゼロ幅不可視文字が末尾1箇所に単一埋め込みされ、復元できること"""
    ks = _make_ks(tmp_path)
    tok = generate_traceability_token(keystore=ks)
    orig_text = "# 第一章 はじめに\n\nこれはテスト本文です。改行も含みます。"

    encoded = encode_zero_width_steganography(orig_text, tok["payload"])
    assert encoded.startswith(orig_text)
    assert encoded.count("\u200D") == 2  # 境界マーカー1ペア（末尾1箇所のみ）

    decoded = decode_zero_width_steganography(encoded)
    assert decoded == tok["payload"]


def test_qr_generation() -> None:
    """QRコード画像が PIL Image として正常に生成されること"""
    img = generate_qr_image("[PAF-v2]|DOC:1234ABCD|DATE:2026-01-01T00:00:00Z|NONCE:0123456789ABCDEF|TAG:0123456789ABCDEF01234567")
    assert isinstance(img, Image.Image)
    assert img.size[0] > 20
    assert img.size[1] > 20


def test_draw_pdf_traceability_stamp_with_and_without_label(tmp_path: Path) -> None:
    """ReportLab キャンバスへのスタンプ描画で DEV が出ず、DOC/日本語LABEL が描画できること"""
    ks = _make_ks(tmp_path)
    out_pdf = str(tmp_path / "stamp_test.pdf")
    c = canvas.Canvas(out_pdf, pagesize=(595, 842))

    tok1 = generate_traceability_token(custom_label="", keystore=ks)
    draw_pdf_traceability_stamp(c, 595, 842, tok1)
    c.showPage()

    tok2 = generate_traceability_token(custom_label="読書メモ", keystore=ks)
    draw_pdf_traceability_stamp(c, 595, 842, tok2)
    c.showPage()
    c.save()

    reader = pypdf.PdfReader(out_pdf)
    assert len(reader.pages) == 2
    p1_text = reader.pages[0].extract_text() or ""
    assert "Personal Use Only" in p1_text
    assert f"DOC: {tok1['doc_id']}" in p1_text
    assert "DEV:" not in p1_text


def test_pdf_protection_uses_random_owner_password(
    tmp_path: Path, monkeypatch
) -> None:
    """PDF編集権限暗号化が閲覧可能かつランダム Owner Password で適用されること"""
    generated_passwords: list[str] = []
    orig_encrypt = pypdf.PdfWriter.encrypt

    def spy_encrypt(self, *args, **kwargs):
        if "owner_password" in kwargs:
            generated_passwords.append(kwargs["owner_password"])
        return orig_encrypt(self, *args, **kwargs)

    monkeypatch.setattr(pypdf.PdfWriter, "encrypt", spy_encrypt)

    for idx in range(2):
        out_pdf = str(tmp_path / f"protect_test_{idx}.pdf")
        c = canvas.Canvas(out_pdf, pagesize=(400, 400))
        c.drawString(50, 200, f"Secure Content {idx}")
        c.showPage()
        c.save()

        apply_pdf_protection(out_pdf)
        reader = pypdf.PdfReader(out_pdf)
        assert reader.is_encrypted is True
        assert f"Secure Content {idx}" in (reader.pages[0].extract_text() or "")

    assert len(generated_passwords) == 2
    assert generated_passwords[0] != generated_passwords[1]
    assert len(generated_passwords[0]) >= 24
