"""
PageAutoFlow - プライバシー保護型ローカルキーストアモジュール

Windows DPAPI（WinDPAPIProtector）を用いてユーザーごとの秘密マスター鍵（32バイト）を
ローカル端末に安全に保護・保存し、HKDF-SHA256 による用途別サブ鍵の導出および
Scrypt + AES-256-GCM によるパスフレーズ保護バックアップ（.pafkey）のエクスポート／インポートを提供する。
"""
import base64
import hashlib
import json
import os
import secrets
import shutil
import sys
import threading
from pathlib import Path
from typing import Any, Dict, Optional, Protocol

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

from kkocr.constants import (
    KEYSTORE_DIR_NAME,
    KEYSTORE_FALLBACK_DIR_NAME,
    KEYSTORE_FILE_NAME,
)
from kkocr.logger import get_logger

logger = get_logger("kkocr.keystore")

# 鍵サイズ・導出定数
MASTER_KEY_LENGTH = 32
HKDF_SALT = b"PageAutoFlow-HKDF-v2"
PURPOSE_TRACEABILITY_SIG = "traceability-hmac-v2"
PURPOSE_KEY_FINGERPRINT = "key-fingerprint-v2"

# DPAPI パラメータ
DPAPI_DESCRIPTION = "PageAutoFlow Master Key"
DPAPI_ENTROPY = b"PageAutoFlow-Keystore-v2"

# バックアップ (.pafkey) フォーマット定数
PAFKEY_FORMAT = "pafkey"
PAFKEY_VERSION = 1
PAFKEY_AAD = b"pafkey-v1"
MIN_PASSPHRASE_LENGTH = 8
SCRYPT_N = 32768
SCRYPT_R = 8
SCRYPT_P = 1
SCRYPT_MAX_N = 2**20


class KeyStoreError(Exception):
    """キーストア操作に関する基底例外"""


class KeyStoreCorruptedError(KeyStoreError):
    """キーストアファイルまたはバックアップファイルの破損・形式不正を示す例外"""


class InvalidPassphraseError(KeyStoreError):
    """バックアップ復号時のパスフレーズ誤り（認証タグ検証失敗）を示す例外"""


class KeyAlreadyExistsError(KeyStoreError):
    """既存の照合鍵が存在する状態で上書き許可なしに復元しようとした場合の例外"""


class KeyProtector(Protocol):
    """マスター鍵の保護・復元を抽象化するプロトコル（DI・テスト用）"""

    def protect(self, data: bytes) -> bytes:
        """平文の鍵バイト列を保護形式へ変換する。"""
        ...

    def unprotect(self, blob: bytes) -> bytes:
        """保護形式のバイト列を平文の鍵バイト列へ復元する。"""
        ...


class WinDPAPIProtector:
    """
    Windows DPAPI（CryptProtectData / CryptUnprotectData）による鍵保護実装。
    CRYPTPROTECT_LOCAL_MACHINE を指定しないため、現在の Windows ログオンユーザー専用で保護される。
    """

    def protect(self, data: bytes) -> bytes:
        """DPAPI を用いて平文バイト列を現在のユーザー向けに暗号化する。"""
        try:
            import win32crypt

            return win32crypt.CryptProtectData(
                data,
                DPAPI_DESCRIPTION,
                DPAPI_ENTROPY,
                None,
                None,
                0,
            )
        except Exception as e:
            raise KeyStoreError(f"DPAPI による鍵の保護に失敗しました: {e}") from e

    def unprotect(self, blob: bytes) -> bytes:
        """DPAPI で保護されたバイト列を復号して返す。"""
        try:
            import win32crypt

            _, plain = win32crypt.CryptUnprotectData(
                blob,
                DPAPI_ENTROPY,
                None,
                None,
                0,
            )
            return bytes(plain)
        except Exception as e:
            raise KeyStoreCorruptedError(
                f"DPAPI による鍵の復号に失敗しました（鍵ファイルが破損しているか別ユーザー/別端末の鍵です）: {e}"
            ) from e


class PosixFileProtector:
    """
    非 Windows 環境（Linux / macOS）向けのローカルファイル保護実装。
    ファイルパーミッション（0600）による所有者限定アクセスとフォーマット識別ヘッダで管理する。
    """

    _MAGIC = b"PAF-POSIX-V2:"

    def protect(self, data: bytes) -> bytes:
        """識別ヘッダを付与して返す。"""
        return self._MAGIC + data

    def unprotect(self, blob: bytes) -> bytes:
        """識別ヘッダを検証して平文データを返す。"""
        if not isinstance(blob, (bytes, bytearray)) or not blob.startswith(self._MAGIC):
            raise KeyStoreCorruptedError("キーストアデータが破損しています")
        return bytes(blob[len(self._MAGIC) :])


def _get_default_protector() -> KeyProtector:
    """実行プラットフォームに応じた既定の鍵保護実装を返す。"""
    if sys.platform == "win32":
        return WinDPAPIProtector()
    return PosixFileProtector()


class InMemoryProtector:
    """
    単体テスト専用のインメモリ鍵保護実装（OS 状態に依存せず検証するための DI 用）。
    本番環境では使用しないこと。
    """

    _MAGIC = b"PAF-INMEM-V2:"

    def protect(self, data: bytes) -> bytes:
        """テスト用に簡易ヘッダを付与して返す。"""
        return self._MAGIC + data

    def unprotect(self, blob: bytes) -> bytes:
        """簡易ヘッダを検証して平文データを返す。"""
        if not isinstance(blob, (bytes, bytearray)) or not blob.startswith(self._MAGIC):
            raise KeyStoreCorruptedError("テスト用キーストアデータが破損しています")
        return bytes(blob[len(self._MAGIC) :])


def get_default_keystore_path() -> Path:
    """
    既定のキーストア保存先パスを返す。
    %LOCALAPPDATA%\\PageAutoFlow\\keystore.bin（LOCALAPPDATA 未設定時は ~/.pageautoflow/keystore.bin）。
    """
    local_app_data = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app_data:
        return Path(local_app_data) / KEYSTORE_DIR_NAME / KEYSTORE_FILE_NAME
    return Path.home() / KEYSTORE_FALLBACK_DIR_NAME / KEYSTORE_FILE_NAME


class KeyStore:
    """
    ローカル秘密マスター鍵の管理・サブ鍵導出・パスフレーズ保護バックアップを担うクラス。
    """

    def __init__(
        self,
        path: Optional[Path] = None,
        protector: Optional[KeyProtector] = None,
    ) -> None:
        self.path: Path = Path(path) if path is not None else get_default_keystore_path()
        self.protector: KeyProtector = (
            protector if protector is not None else _get_default_protector()
        )
        self._lock = threading.RLock()

    def exists(self) -> bool:
        """キーストアファイルが存在するかどうかを返す。"""
        return self.path.is_file()

    def _save_master_key_atomic(self, master_key: bytes) -> None:
        """保護済みマスター鍵を一時ファイル経由で原子的に保存する。"""
        if len(master_key) != MASTER_KEY_LENGTH:
            raise ValueError(
                f"マスター鍵の長さが不正です: expected={MASTER_KEY_LENGTH}, actual={len(master_key)}"
            )
        self.path.parent.mkdir(parents=True, exist_ok=True)
        protected_blob = self.protector.protect(master_key)
        tmp_name = f".{self.path.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
        tmp_path = self.path.parent / tmp_name
        try:
            with open(tmp_path, "wb") as f:
                f.write(protected_blob)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, self.path)
            if sys.platform != "win32":
                try:
                    os.chmod(self.path, 0o600)
                except OSError:
                    pass
        except Exception:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise

    def get_or_create_master_key(self) -> bytes:
        """
        32バイトのマスター鍵を取得する。未作成時のみ新規生成して保存する。
        既存ファイルが破損・復号不能な場合は無断上書きせず KeyStoreCorruptedError を送出する。
        """
        with self._lock:
            if self.path.exists():
                if not self.path.is_file():
                    raise KeyStoreCorruptedError(
                        f"キーストアパスが通常ファイルではありません: {self.path}"
                    )
                try:
                    blob = self.path.read_bytes()
                except OSError as e:
                    raise KeyStoreCorruptedError(
                        f"キーストアファイルの読み込みに失敗しました: {e}"
                    ) from e

                if not blob:
                    raise KeyStoreCorruptedError("キーストアファイルが空です")

                try:
                    master_key = self.protector.unprotect(blob)
                except KeyStoreCorruptedError:
                    raise
                except Exception as e:
                    raise KeyStoreCorruptedError(
                        f"キーストアの復号に失敗しました: {e}"
                    ) from e

                if len(master_key) != MASTER_KEY_LENGTH:
                    raise KeyStoreCorruptedError(
                        f"復号されたマスター鍵の長さが不正です: {len(master_key)} bytes"
                    )
                return master_key

            master_key = os.urandom(MASTER_KEY_LENGTH)
            self._save_master_key_atomic(master_key)
            logger.info("新しい照合用マスター鍵を生成しました: %s", self.path)
            return master_key

    def derive_subkey(self, purpose: str, length: int = 32) -> bytes:
        """HKDF-SHA256 を用いて用途別のサブ鍵を導出する。"""
        if not purpose or not isinstance(purpose, str):
            raise ValueError("purpose には空でない文字列を指定してください")
        if length <= 0:
            raise ValueError("length には 1 以上の整数を指定してください")
        master_key = self.get_or_create_master_key()
        hkdf = HKDF(
            algorithm=hashes.SHA256(),
            length=length,
            salt=HKDF_SALT,
            info=purpose.encode("utf-8"),
        )
        return hkdf.derive(master_key)

    def get_key_fingerprint(self) -> str:
        """
        設定画面表示用の照合鍵識別子（KEY-XXXX-XXXX 形式）を返す。
        この値は出力ファイルへは埋め込まず、ユーザーが鍵の一致を確認する用途にのみ使用する。
        """
        subkey = self.derive_subkey(PURPOSE_KEY_FINGERPRINT, length=32)
        digest = hashlib.sha256(subkey).hexdigest().upper()
        return f"KEY-{digest[:4]}-{digest[4:8]}"

    def export_backup(self, passphrase: str, dest_path: Path) -> None:
        """
        現在のマスター鍵をパスフレーズで暗号化し、.pafkey JSON 形式で書き出す。
        パスフレーズは最低8文字を必須とする。
        """
        if not isinstance(passphrase, str) or len(passphrase) < MIN_PASSPHRASE_LENGTH:
            raise ValueError(
                f"パスフレーズは {MIN_PASSPHRASE_LENGTH} 文字以上で指定してください"
            )

        with self._lock:
            master_key = self.get_or_create_master_key()
            fingerprint = self.get_key_fingerprint()

        salt = os.urandom(16)
        kdf = Scrypt(
            salt=salt,
            length=32,
            n=SCRYPT_N,
            r=SCRYPT_R,
            p=SCRYPT_P,
        )
        kek = kdf.derive(passphrase.encode("utf-8"))
        nonce = os.urandom(12)
        ciphertext = AESGCM(kek).encrypt(nonce, master_key, PAFKEY_AAD)

        envelope: Dict[str, Any] = {
            "format": PAFKEY_FORMAT,
            "version": PAFKEY_VERSION,
            "kdf": {
                "name": "scrypt",
                "n": SCRYPT_N,
                "r": SCRYPT_R,
                "p": SCRYPT_P,
                "salt_b64": base64.b64encode(salt).decode("ascii"),
            },
            "cipher": {
                "name": "aes-256-gcm",
                "nonce_b64": base64.b64encode(nonce).decode("ascii"),
                "aad": PAFKEY_AAD.decode("ascii"),
            },
            "ciphertext_b64": base64.b64encode(ciphertext).decode("ascii"),
            "key_fingerprint": fingerprint,
        }

        dest = Path(dest_path)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp_name = f".{dest.name}.{os.getpid()}.{secrets.token_hex(4)}.tmp"
        tmp_path = dest.parent / tmp_name
        try:
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(envelope, f, ensure_ascii=False, indent=2)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp_path, dest)
        except Exception:
            if tmp_path.exists():
                try:
                    tmp_path.unlink()
                except OSError:
                    pass
            raise

    @staticmethod
    def _parse_backup_envelope(src_path: Path) -> Dict[str, Any]:
        """バックアップ JSON ファイルを読み込み、スキーマと KDF パラメータを検証する。"""
        if not src_path.is_file():
            raise KeyStoreCorruptedError(
                f"バックアップファイルが見つかりません: {src_path}"
            )
        try:
            raw_text = src_path.read_text(encoding="utf-8")
            data = json.loads(raw_text)
        except Exception as e:
            raise KeyStoreCorruptedError(
                f"バックアップファイルの解析に失敗しました: {e}"
            ) from e

        if not isinstance(data, dict):
            raise KeyStoreCorruptedError("バックアップファイルが JSON オブジェクトではありません")
        if data.get("format") != PAFKEY_FORMAT or data.get("version") != PAFKEY_VERSION:
            raise KeyStoreCorruptedError("未対応のバックアップ形式またはバージョンです")

        kdf_info = data.get("kdf")
        cipher_info = data.get("cipher")
        if not isinstance(kdf_info, dict) or not isinstance(cipher_info, dict):
            raise KeyStoreCorruptedError("バックアップの KDF または暗号定義が不正です")
        if kdf_info.get("name") != "scrypt":
            raise KeyStoreCorruptedError("未対応の KDF アルゴリズムです")
        if cipher_info.get("name") != "aes-256-gcm":
            raise KeyStoreCorruptedError("未対応の暗号アルゴリズムです")
        if cipher_info.get("aad") != PAFKEY_AAD.decode("ascii"):
            raise KeyStoreCorruptedError("バックアップの AAD 設定が不正です")

        n_val = kdf_info.get("n")
        r_val = kdf_info.get("r")
        p_val = kdf_info.get("p")
        if (
            isinstance(n_val, bool)
            or isinstance(r_val, bool)
            or isinstance(p_val, bool)
            or not isinstance(n_val, int)
            or not isinstance(r_val, int)
            or not isinstance(p_val, int)
        ):
            raise KeyStoreCorruptedError("Scrypt パラメータの型が不正です")
        if n_val < 2 or n_val > SCRYPT_MAX_N or (n_val & (n_val - 1)) != 0:
            raise KeyStoreCorruptedError(
                f"Scrypt n パラメータが許容範囲外です: {n_val}"
            )
        if r_val <= 0 or p_val <= 0:
            raise KeyStoreCorruptedError("Scrypt r/p パラメータが不正です")

        try:
            salt = base64.b64decode(kdf_info["salt_b64"], validate=True)
            nonce = base64.b64decode(cipher_info["nonce_b64"], validate=True)
            ciphertext = base64.b64decode(data["ciphertext_b64"], validate=True)
        except Exception as e:
            raise KeyStoreCorruptedError(
                f"バックアップ内の Base64 データが破損しています: {e}"
            ) from e

        if len(salt) < 8 or len(nonce) != 12 or len(ciphertext) < 16:
            raise KeyStoreCorruptedError("バックアップ内の暗号パラメータ長が不正です")

        return {
            "n": n_val,
            "r": r_val,
            "p": p_val,
            "salt": salt,
            "nonce": nonce,
            "ciphertext": ciphertext,
        }

    def import_backup(
        self,
        passphrase: str,
        src_path: Path,
        *,
        overwrite: bool = False,
    ) -> str:
        """
        .pafkey バックアップファイルを復号してローカルキーストアへ復元し、
        復元された鍵の key_fingerprint を返す。
        """
        if not isinstance(passphrase, str) or not passphrase:
            raise InvalidPassphraseError("パスフレーズを入力してください")

        parsed = self._parse_backup_envelope(Path(src_path))
        kdf = Scrypt(
            salt=parsed["salt"],
            length=32,
            n=parsed["n"],
            r=parsed["r"],
            p=parsed["p"],
        )
        kek = kdf.derive(passphrase.encode("utf-8"))
        try:
            master_key = AESGCM(kek).decrypt(
                parsed["nonce"],
                parsed["ciphertext"],
                PAFKEY_AAD,
            )
        except InvalidTag as e:
            raise InvalidPassphraseError(
                "パスフレーズが正しくないか、バックアップデータが破損しています"
            ) from e

        if len(master_key) != MASTER_KEY_LENGTH:
            raise KeyStoreCorruptedError(
                f"復元されたマスター鍵の長さが不正です: {len(master_key)} bytes"
            )

        with self._lock:
            if self.path.exists():
                if not overwrite:
                    raise KeyAlreadyExistsError(
                        "既にローカル照合鍵が存在します。上書きする場合は overwrite=True を指定してください。"
                    )
                bak_path = self.path.with_name(f"{self.path.name}.bak")
                try:
                    shutil.copy2(self.path, bak_path)
                except OSError as e:
                    raise KeyStoreError(
                        f"既存鍵のバックアップ退避に失敗しました: {e}"
                    ) from e

            self._save_master_key_atomic(master_key)
            logger.info("バックアップから照合用マスター鍵を復元しました: %s", self.path)
            return self.get_key_fingerprint()


_default_keystore: Optional[KeyStore] = None
_default_keystore_lock = threading.Lock()


def get_default_keystore() -> KeyStore:
    """アプリケーション既定の KeyStore シングルトンインスタンスを返す。"""
    global _default_keystore
    with _default_keystore_lock:
        if _default_keystore is None:
            _default_keystore = KeyStore()
        return _default_keystore


def reset_default_keystore() -> None:
    """既定の KeyStore シングルトンをリセットする（主にテスト用）。"""
    global _default_keystore
    with _default_keystore_lock:
        _default_keystore = None
