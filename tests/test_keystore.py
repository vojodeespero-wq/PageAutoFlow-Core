"""
PageAutoFlow - キーストア（DPAPI / HKDF / .pafkey バックアップ）単体テスト
"""
import json
from pathlib import Path
import sys
import pytest

from kkocr.keystore import (
    InMemoryProtector,
    InvalidPassphraseError,
    KeyAlreadyExistsError,
    KeyStore,
    KeyStoreCorruptedError,
    PURPOSE_KEY_FINGERPRINT,
    PURPOSE_TRACEABILITY_SIG,
    WinDPAPIProtector,
    get_default_keystore,
    get_default_keystore_path,
    reset_default_keystore,
)


def test_get_default_keystore_path_with_and_without_localappdata(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """LOCALAPPDATA の有無に応じて既定のキーストア保存先パスが解決されること"""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "LocalApp"))
    p1 = get_default_keystore_path()
    assert p1 == tmp_path / "LocalApp" / "PageAutoFlow" / "keystore.bin"

    monkeypatch.delenv("LOCALAPPDATA", raising=False)
    monkeypatch.setattr(Path, "home", lambda: tmp_path / "FakeHome")
    p2 = get_default_keystore_path()
    assert p2 == tmp_path / "FakeHome" / ".pageautoflow" / "keystore.bin"


def test_keystore_create_and_reload_with_in_memory_protector(tmp_path: Path) -> None:
    """初回生成時に32バイト鍵を作成して保存し、次回は同一鍵を読み込むこと"""
    ks_path = tmp_path / "sub" / "keystore.bin"
    ks = KeyStore(path=ks_path, protector=InMemoryProtector())

    assert ks.exists() is False
    k1 = ks.get_or_create_master_key()
    assert len(k1) == 32
    assert ks.exists() is True

    ks2 = KeyStore(path=ks_path, protector=InMemoryProtector())
    k2 = ks2.get_or_create_master_key()
    assert k1 == k2


def test_keystore_corrupted_file_not_overwritten(tmp_path: Path) -> None:
    """破損したキーストアファイルは無断上書きせず KeyStoreCorruptedError を送出すること"""
    ks_path = tmp_path / "keystore.bin"
    broken_bytes = b"CORRUPTED_DATA_DO_NOT_TOUCH"
    ks_path.write_bytes(broken_bytes)

    ks = KeyStore(path=ks_path, protector=InMemoryProtector())
    with pytest.raises(KeyStoreCorruptedError):
        ks.get_or_create_master_key()

    # 無断上書きされていないことを確認
    assert ks_path.read_bytes() == broken_bytes

    # 長さ不正（32バイト未満）の場合も破損扱い
    short_blob = InMemoryProtector().protect(b"too-short")
    ks_path.write_bytes(short_blob)
    with pytest.raises(KeyStoreCorruptedError):
        ks.get_or_create_master_key()
    assert ks_path.read_bytes() == short_blob


def test_derive_subkey_and_fingerprint(tmp_path: Path) -> None:
    """HKDF による用途別サブ鍵導出と KEY-XXXX-XXXX 形式フィンガープリントの検証"""
    ks = KeyStore(path=tmp_path / "keystore.bin", protector=InMemoryProtector())

    sig_key1 = ks.derive_subkey(PURPOSE_TRACEABILITY_SIG)
    sig_key2 = ks.derive_subkey(PURPOSE_TRACEABILITY_SIG)
    fp_key = ks.derive_subkey(PURPOSE_KEY_FINGERPRINT)
    short_key = ks.derive_subkey("custom-purpose", length=16)

    assert len(sig_key1) == 32
    assert sig_key1 == sig_key2
    assert sig_key1 != fp_key
    assert len(short_key) == 16

    fp = ks.get_key_fingerprint()
    parts = fp.split("-")
    assert len(parts) == 3
    assert parts[0] == "KEY"
    assert len(parts[1]) == 4 and len(parts[2]) == 4
    assert ks.get_key_fingerprint() == fp


def test_export_and_import_backup_roundtrip(tmp_path: Path) -> None:
    """バックアップ (.pafkey) のエクスポート・インポートで同一鍵とフィンガープリントが復元されること"""
    src_ks = KeyStore(path=tmp_path / "src_ks.bin", protector=InMemoryProtector())
    orig_fp = src_ks.get_key_fingerprint()
    orig_sig_key = src_ks.derive_subkey(PURPOSE_TRACEABILITY_SIG)

    backup_path = tmp_path / "backup.pafkey"

    # 8文字未満パスフレーズは ValueError
    with pytest.raises(ValueError):
        src_ks.export_backup("short", backup_path)

    src_ks.export_backup("correct-passphrase-123", backup_path)
    assert backup_path.is_file()

    envelope = json.loads(backup_path.read_text(encoding="utf-8"))
    assert envelope["format"] == "pafkey"
    assert envelope["version"] == 1
    assert envelope["kdf"]["name"] == "scrypt"
    assert envelope["cipher"]["name"] == "aes-256-gcm"
    assert envelope["key_fingerprint"] == orig_fp

    # 別ストアへ復元
    dst_ks = KeyStore(path=tmp_path / "dst_ks.bin", protector=InMemoryProtector())
    restored_fp = dst_ks.import_backup("correct-passphrase-123", backup_path)
    assert restored_fp == orig_fp
    assert dst_ks.derive_subkey(PURPOSE_TRACEABILITY_SIG) == orig_sig_key


def test_import_backup_error_and_overwrite_handling(tmp_path: Path) -> None:
    """誤パスフレーズ・破損データ・既存鍵上書き制御 (.bak退避) の検証"""
    src_ks = KeyStore(path=tmp_path / "src.bin", protector=InMemoryProtector())
    src_fp = src_ks.get_key_fingerprint()
    backup_path = tmp_path / "key.pafkey"
    src_ks.export_backup("my-strong-passphrase", backup_path)

    # 既存別鍵を持つ宛先ストア
    dst_path = tmp_path / "dst.bin"
    dst_ks = KeyStore(path=dst_path, protector=InMemoryProtector())
    old_fp = dst_ks.get_key_fingerprint()
    assert old_fp != src_fp

    # 誤パスフレーズは InvalidPassphraseError（既存鍵無傷）
    with pytest.raises(InvalidPassphraseError):
        dst_ks.import_backup("wrong-passphrase", backup_path, overwrite=True)
    assert dst_ks.get_key_fingerprint() == old_fp

    # 既存鍵あり + overwrite=False は KeyAlreadyExistsError
    with pytest.raises(KeyAlreadyExistsError):
        dst_ks.import_backup("my-strong-passphrase", backup_path, overwrite=False)
    assert dst_ks.get_key_fingerprint() == old_fp

    # overwrite=True で .bak 退避の上、復元置換
    restored_fp = dst_ks.import_backup(
        "my-strong-passphrase", backup_path, overwrite=True
    )
    assert restored_fp == src_fp
    assert dst_ks.get_key_fingerprint() == src_fp
    assert (tmp_path / "dst.bin.bak").is_file()

    # 不正な Scrypt n 上限超過は KeyStoreCorruptedError
    tampered = json.loads(backup_path.read_text(encoding="utf-8"))
    tampered["kdf"]["n"] = 2**21
    bad_n_path = tmp_path / "bad_n.pafkey"
    bad_n_path.write_text(json.dumps(tampered), encoding="utf-8")
    with pytest.raises(KeyStoreCorruptedError):
        dst_ks.import_backup("my-strong-passphrase", bad_n_path, overwrite=True)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows DPAPI is only available on Windows")
def test_win_dpapi_protector_roundtrip(tmp_path: Path) -> None:
    """Windows DPAPI 実機での保護・復号ラウンドトリップと破損時例外の検証"""
    protector = WinDPAPIProtector()
    secret = b"0123456789abcdef0123456789abcdef"
    blob = protector.protect(secret)
    assert blob != secret
    assert protector.unprotect(blob) == secret

    with pytest.raises(KeyStoreCorruptedError):
        protector.unprotect(b"not-a-valid-dpapi-blob")

    ks = KeyStore(path=tmp_path / "dpapi_keystore.bin", protector=protector)
    k1 = ks.get_or_create_master_key()
    k2 = KeyStore(path=tmp_path / "dpapi_keystore.bin", protector=protector).get_or_create_master_key()
    assert len(k1) == 32
    assert k1 == k2


def test_default_keystore_singleton(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """get_default_keystore と reset_default_keystore のシングルトン制御"""
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    reset_default_keystore()
    try:
        ks1 = get_default_keystore()
        ks2 = get_default_keystore()
        assert ks1 is ks2
        assert ks1.path == tmp_path / "Local" / "PageAutoFlow" / "keystore.bin"

        reset_default_keystore()
        ks3 = get_default_keystore()
        assert ks3 is not ks1
    finally:
        reset_default_keystore()
