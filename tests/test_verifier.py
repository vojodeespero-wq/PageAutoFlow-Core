"""
PageAutoFlow - 真正性・トレーサビリティ検証（v2）単体テスト
"""
import io
from pathlib import Path
import zipfile

from PIL import Image
from reportlab.pdfgen import canvas

from kkocr.keystore import InMemoryProtector, KeyStore
from kkocr.security import (
    apply_pdf_protection,
    draw_pdf_traceability_stamp,
    encode_zero_width_steganography,
    generate_qr_image,
    generate_traceability_token,
)
from kkocr.verifier import (
    VerificationStatus,
    verify_epub,
    verify_file,
    verify_pdf,
    verify_text,
)


def _make_ks(tmp_path: Path, name: str = "ks.bin") -> KeyStore:
    return KeyStore(path=tmp_path / name, protector=InMemoryProtector())


def _create_v2_pdf(
    out_path: Path,
    *,
    subject_meta: str = "",
    hidden_text: str = "",
    stamp_token: dict | None = None,
    protect: bool = False,
) -> None:
    c = canvas.Canvas(str(out_path), pagesize=(595, 842))
    c.setAuthor("PageAutoFlow")
    c.setCreator("PageAutoFlow")
    c.setProducer("PageAutoFlow")
    if subject_meta:
        c.setSubject(subject_meta)
    c.drawString(50, 780, "Sample PDF Body")
    if hidden_text:
        t_obj = c.beginText(50, 50)
        t_obj.setTextRenderMode(3)
        t_obj.textLine(hidden_text)
        c.drawText(t_obj)
    if stamp_token is not None:
        draw_pdf_traceability_stamp(c, 595, 842, stamp_token)
    c.showPage()
    c.save()
    if protect:
        apply_pdf_protection(str(out_path))


def _create_v2_epub(
    out_path: Path,
    *,
    opf_rights: str = "Personal Use Only",
    xhtml_body: str = "<p>Sample Chapter</p>",
    qr_payload: str | None = None,
) -> None:
    opf_xml = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0">
  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">
    <dc:title>Test Book</dc:title>
    <dc:creator>PageAutoFlow</dc:creator>
    <dc:rights>{opf_rights}</dc:rights>
  </metadata>
  <manifest>
    <item id="ch1" href="chapter1.xhtml" media-type="application/xhtml+xml"/>
  </manifest>
  <spine><itemref idref="ch1"/></spine>
</package>"""
    xhtml = f"""<?xml version="1.0" encoding="utf-8"?>
<html xmlns="http://www.w3.org/1999/xhtml">
<body>{xhtml_body}</body>
</html>"""
    with zipfile.ZipFile(str(out_path), "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("mimetype", "application/epub+zip")
        zf.writestr("OEBPS/content.opf", opf_xml)
        zf.writestr("OEBPS/chapter1.xhtml", xhtml)
        if qr_payload is not None:
            qr_img = generate_qr_image(qr_payload, box_size=4, border=2)
            bg = Image.new("RGB", (400, 400), color=(255, 255, 255))
            bg.paste(qr_img, (50, 50))
            buf = io.BytesIO()
            bg.save(buf, format="PNG")
            zf.writestr("OEBPS/images/page_0001.png", buf.getvalue())


def test_verify_pdf_all_detection_routes_and_statuses(tmp_path: Path) -> None:
    """PDF のメタデータ・透明テキスト・QRコード検出と4ステータス判定を検証する"""
    own_ks = _make_ks(tmp_path, "own.bin")
    other_ks = _make_ks(tmp_path, "other.bin")
    tok = generate_traceability_token(custom_label="個人メモ", keystore=own_ks)

    # 1. 不可視メタデータ + 透明テキスト + 権限保護 (QRなし) -> VALID_OWN_KEY
    pdf_stealth = tmp_path / "stealth.pdf"
    _create_v2_pdf(
        pdf_stealth,
        subject_meta=tok["payload"],
        hidden_text=tok["payload"],
        protect=True,
    )
    res_stealth = verify_pdf(str(pdf_stealth), keystore=own_ks)
    assert res_stealth["status"] == VerificationStatus.VALID_OWN_KEY
    assert res_stealth["valid"] is True
    assert res_stealth["doc_id"] == tok["doc_id"]
    assert res_stealth["nonce"] == tok["nonce"]
    assert res_stealth["label"] == "個人メモ"
    assert res_stealth["tag"] == tok["tag"]
    assert res_stealth["is_encrypted"] is True
    assert res_stealth["has_protection"] is True
    assert res_stealth["key_fingerprint"] == own_ks.get_key_fingerprint()
    assert any("メタデータ" in d or "テキスト" in d for d in res_stealth["detected_via"])

    # 別鍵で照合 -> FOREIGN_OR_TAMPERED
    res_foreign = verify_pdf(str(pdf_stealth), keystore=other_ks)
    assert res_foreign["status"] == VerificationStatus.FOREIGN_OR_TAMPERED
    assert res_foreign["valid"] is False
    assert res_foreign["doc_id"] == tok["doc_id"]

    # 2. QR スタンプのみ埋め込んだ PDF -> QR から検出して VALID_OWN_KEY
    pdf_qr = tmp_path / "qr_only.pdf"
    _create_v2_pdf(pdf_qr, stamp_token=tok)
    res_qr = verify_pdf(str(pdf_qr), keystore=own_ks)
    assert res_qr["status"] == VerificationStatus.VALID_OWN_KEY
    assert res_qr["valid"] is True
    assert any("QR" in d for d in res_qr["detected_via"])

    # 3. トークンなし PDF -> NO_TOKEN
    pdf_plain = tmp_path / "plain.pdf"
    _create_v2_pdf(pdf_plain)
    res_none = verify_pdf(str(pdf_plain), keystore=own_ks)
    assert res_none["status"] == VerificationStatus.NO_TOKEN
    assert res_none["valid"] is False

    # 4. 破損 PDF / 不在 PDF -> FILE_ERROR
    bad_pdf = tmp_path / "broken.pdf"
    bad_pdf.write_bytes(b"not a pdf binary")
    res_broken = verify_pdf(str(bad_pdf), keystore=own_ks)
    assert res_broken["status"] == VerificationStatus.FILE_ERROR
    assert res_broken["valid"] is False

    res_missing = verify_pdf(str(tmp_path / "missing.pdf"), keystore=own_ks)
    assert res_missing["status"] == VerificationStatus.FILE_ERROR
    assert res_missing["valid"] is False


def test_verify_epub_routes_and_statuses(tmp_path: Path) -> None:
    """EPUB の OPF・ゼロ幅文字・QRコード検出とステータス判定を検証する"""
    own_ks = _make_ks(tmp_path, "own.bin")
    other_ks = _make_ks(tmp_path, "other.bin")
    tok = generate_traceability_token(custom_label="A&B", keystore=own_ks)

    # 1. OPF + XHTML ゼロ幅文字 (XMLエスケープ含む) -> VALID_OWN_KEY
    epub_reflow = tmp_path / "reflow.epub"
    zw_body = encode_zero_width_steganography("<p>本文テキスト</p>", tok["payload"])
    _create_v2_epub(
        epub_reflow,
        opf_rights=f"Personal Use Only | {tok['payload'].replace('&', '&amp;')}",
        xhtml_body=zw_body,
    )
    res_reflow = verify_epub(str(epub_reflow), keystore=own_ks)
    assert res_reflow["status"] == VerificationStatus.VALID_OWN_KEY
    assert res_reflow["valid"] is True
    assert res_reflow["label"] == "A&B"
    assert any("ゼロ幅" in d for d in res_reflow["detected_via"])
    assert any("OPF" in d for d in res_reflow["detected_via"])

    # 別鍵 -> FOREIGN_OR_TAMPERED
    res_foreign = verify_epub(str(epub_reflow), keystore=other_ks)
    assert res_foreign["status"] == VerificationStatus.FOREIGN_OR_TAMPERED
    assert res_foreign["valid"] is False

    # 2. 内部画像 QR コードのみ -> VALID_OWN_KEY
    epub_qr = tmp_path / "fixed_qr.epub"
    _create_v2_epub(epub_qr, qr_payload=tok["payload"])
    res_qr = verify_epub(str(epub_qr), keystore=own_ks)
    assert res_qr["status"] == VerificationStatus.VALID_OWN_KEY
    assert any("QR" in d for d in res_qr["detected_via"])

    # 3. トークンなし EPUB -> NO_TOKEN
    epub_plain = tmp_path / "plain.epub"
    _create_v2_epub(epub_plain)
    assert verify_epub(str(epub_plain), keystore=own_ks)["status"] == VerificationStatus.NO_TOKEN

    # 4. 破損 EPUB -> FILE_ERROR
    bad_epub = tmp_path / "bad.epub"
    bad_epub.write_bytes(b"not a zip")
    assert verify_epub(str(bad_epub), keystore=own_ks)["status"] == VerificationStatus.FILE_ERROR


def test_verify_text_and_verify_file_dispatcher(tmp_path: Path) -> None:
    """verify_text および verify_file のディスパッチとステータスを検証する"""
    ks = _make_ks(tmp_path)
    tok = generate_traceability_token(keystore=ks)

    # 空テキスト -> NO_TOKEN
    res_empty = verify_text("", keystore=ks)
    assert res_empty["status"] == VerificationStatus.NO_TOKEN
    assert res_empty["valid"] is False

    # 非対応拡張子 -> FILE_ERROR
    xyz = tmp_path / "sample.xyz"
    xyz.write_text("dummy", encoding="utf-8")
    res_xyz = verify_file(str(xyz), keystore=ks)
    assert res_xyz["status"] == VerificationStatus.FILE_ERROR
    assert res_xyz["valid"] is False

    # Markdown 末尾ゼロ幅埋め込み -> VALID_OWN_KEY
    md_path = tmp_path / "doc.md"
    md_path.write_text(
        encode_zero_width_steganography("# 見出し\n\n本文です。", tok["payload"]),
        encoding="utf-8",
    )
    res_md = verify_file(str(md_path), keystore=ks)
    assert res_md["status"] == VerificationStatus.VALID_OWN_KEY
    assert res_md["valid"] is True
    assert res_md["format"] == "Markdown"
