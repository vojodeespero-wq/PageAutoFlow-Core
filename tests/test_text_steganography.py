"""
PageAutoFlow - Markdown / テキストの単一末尾ゼロ幅不可視文字ステガノグラフィおよび検証テスト（v2）
"""
import os
from pathlib import Path

from kkocr.keystore import InMemoryProtector, KeyStore
import kkocr.security as security_mod
from kkocr.security import (
    _ZW_0,
    _ZW_1,
    _ZW_SEP,
    decode_zero_width_steganography,
    encode_zero_width_steganography,
    generate_traceability_token,
)
from kkocr.verifier import VerificationStatus, verify_file, verify_text


def _make_ks(tmp_path: Path, name: str = "ks.bin") -> KeyStore:
    return KeyStore(path=tmp_path / name, protector=InMemoryProtector())


def test_single_tail_embedding_preserves_markdown_structures(tmp_path: Path) -> None:
    """末尾1箇所のみの単一埋め込みで、コードブロック・テーブル・本文構造を壊さないこと"""
    assert not hasattr(security_mod, "encode_zero_width_steganography_paragraphs")

    ks = _make_ks(tmp_path)
    tok = generate_traceability_token(custom_label="読書メモ", keystore=ks)
    payload = tok["payload"]

    sample_markdown = (
        "# 第1章 吾輩は猫である\n\n"
        "吾輩は猫である。名前はまだ無い。\n\n"
        "```python\n"
        "def hello():\n"
        "    print('Hello world')\n"
        "```\n\n"
        "| Word | Meaning |\n"
        "| --- | --- |\n"
        "| Book | 本 |"
    )

    signed_text = encode_zero_width_steganography(sample_markdown, payload)

    # テーブルで終わる場合は改行を挟んで末尾1箇所のみに付与される
    assert signed_text.startswith(sample_markdown + "\n")
    assert signed_text.count(_ZW_SEP) == 2

    # 本文中盤のコードブロックやテーブル行にはゼロ幅文字が混入しない
    head_part = signed_text.rsplit("\n", 1)[0]
    assert _ZW_0 not in head_part
    assert _ZW_1 not in head_part
    assert _ZW_SEP not in head_part

    # PII 非含有
    comp_name = os.environ.get("COMPUTERNAME", "")
    if comp_name:
        assert comp_name not in payload
    assert "DEV-" not in payload
    assert "HOST:" not in payload

    decoded = decode_zero_width_steganography(signed_text)
    assert decoded == payload


def test_verify_text_statuses_v2(tmp_path: Path) -> None:
    """verify_text が VALID_OWN_KEY / FOREIGN_OR_TAMPERED / NO_TOKEN を正しく判定すること"""
    own_ks = _make_ks(tmp_path, "own.bin")
    other_ks = _make_ks(tmp_path, "other.bin")
    tok = generate_traceability_token(keystore=own_ks)
    payload = tok["payload"]
    plain_text = "これはテスト用のプレーンテキストです。\n特に秘密情報はありません。"

    # 1. トークンなし -> NO_TOKEN
    res_none = verify_text(plain_text, keystore=own_ks)
    assert res_none["status"] == VerificationStatus.NO_TOKEN
    assert res_none["valid"] is False

    # 2. ゼロ幅不可視文字（同一鍵）-> VALID_OWN_KEY
    signed_text = encode_zero_width_steganography(plain_text, payload)
    res_valid = verify_text(signed_text, keystore=own_ks)
    assert res_valid["status"] == VerificationStatus.VALID_OWN_KEY
    assert res_valid["valid"] is True
    assert res_valid["doc_id"] == tok["doc_id"]
    assert res_valid["tag"] == tok["tag"]

    # 3. 別鍵で照合 -> FOREIGN_OR_TAMPERED
    res_foreign = verify_text(signed_text, keystore=other_ks)
    assert res_foreign["status"] == VerificationStatus.FOREIGN_OR_TAMPERED
    assert res_foreign["valid"] is False

    # 4. 平文トークン改ざん -> FOREIGN_OR_TAMPERED
    fake_tag = "0" * 24 if tok["tag"] != "0" * 24 else "F" * 24
    tampered_payload = payload.replace(tok["tag"], fake_tag)
    res_tampered = verify_text(f"{plain_text}\n\n{tampered_payload}", keystore=own_ks)
    assert res_tampered["status"] == VerificationStatus.FOREIGN_OR_TAMPERED
    assert res_tampered["valid"] is False


def test_verify_file_md_and_txt_v2(tmp_path: Path) -> None:
    """verify_file による .md / .txt ファイルおよび不在ファイルの検証"""
    ks = _make_ks(tmp_path)
    tok = generate_traceability_token(custom_label="notes", keystore=ks)
    original_text = "# 会議議事録\n\n本日の決定事項について報告します。"
    signed_text = encode_zero_width_steganography(original_text, tok["payload"])

    md_file = tmp_path / "meeting_notes.md"
    md_file.write_text(signed_text, encoding="utf-8")
    res_md = verify_file(str(md_file), keystore=ks)
    assert res_md["status"] == VerificationStatus.VALID_OWN_KEY
    assert res_md["valid"] is True
    assert res_md["format"] == "Markdown"
    assert res_md["label"] == "notes"

    txt_file = tmp_path / "meeting_notes.txt"
    txt_file.write_text(signed_text, encoding="utf-8")
    res_txt = verify_file(str(txt_file), keystore=ks)
    assert res_txt["status"] == VerificationStatus.VALID_OWN_KEY
    assert res_txt["valid"] is True
    assert res_txt["format"] == "Text"

    res_nf = verify_file(str(tmp_path / "not_found.md"), keystore=ks)
    assert res_nf["status"] == VerificationStatus.FILE_ERROR
    assert res_nf["valid"] is False
