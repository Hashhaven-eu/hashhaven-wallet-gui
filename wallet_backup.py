"""
Password-protected HashHaven wallet backups.

Format: JSON envelope with scrypt key derivation and AES-256-GCM.
The encrypted payload may contain WIFs; they are never written in plaintext.
"""
from __future__ import annotations

import base64
import json
import os
import time
from typing import Any, Dict, List, Optional

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt

BACKUP_MAGIC = "HHV-WALLET-BACKUP"
BACKUP_VERSION = 1
SCRYPT_N = 2 ** 15
SCRYPT_R = 8
SCRYPT_P = 1
KEY_LEN = 32
SALT_LEN = 16
NONCE_LEN = 12
MIN_PASSWORD_LEN = 8


class BackupError(ValueError):
    """Raised when a backup cannot be created or restored."""


def _b64e(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _b64d(text: str) -> bytes:
    return base64.b64decode(text.encode("ascii"))


def _derive_key(password: str, salt: bytes, n: int, r: int, p: int) -> bytes:
    if not isinstance(password, str) or password == "":
        raise BackupError("Backup password is required")
    kdf = Scrypt(salt=salt, length=KEY_LEN, n=n, r=r, p=p)
    return kdf.derive(password.encode("utf-8"))


def validate_password(password: str, confirm: Optional[str] = None) -> None:
    if password is None or len(password) < MIN_PASSWORD_LEN:
        raise BackupError(f"Password must be at least {MIN_PASSWORD_LEN} characters")
    if confirm is not None and password != confirm:
        raise BackupError("Password confirmation does not match")


def build_payload(
    entries: List[Dict[str, Any]],
    *,
    network: str = "main",
    extra: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    clean_entries = []
    for item in entries:
        clean_entries.append(
            {
                "label": item.get("label", "main"),
                "address": item.get("address", ""),
                "wif": item.get("wif", ""),
                "pubkey": item.get("pubkey", ""),
                "created_at": item.get("created_at", ""),
            }
        )
    payload = {
        "coin": "HHV",
        "network": network,
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "addresses": clean_entries,
    }
    if extra:
        payload["extra"] = extra
    return payload


def attach_node_wallet_bytes(payload: Dict[str, Any], wallet_bytes: bytes) -> Dict[str, Any]:
    extra = dict(payload.get("extra") or {})
    extra["node_wallet_b64"] = base64.b64encode(wallet_bytes).decode("ascii")
    payload["extra"] = extra
    return payload


def extract_node_wallet_bytes(payload: Dict[str, Any]) -> Optional[bytes]:
    extra = payload.get("extra") or {}
    blob = extra.get("node_wallet_b64")
    if not blob:
        return None
    return base64.b64decode(blob.encode("ascii"))


def encrypt_backup(
    payload: Dict[str, Any],
    password: str,
    *,
    n: int = SCRYPT_N,
    r: int = SCRYPT_R,
    p: int = SCRYPT_P,
) -> Dict[str, Any]:
    validate_password(password)
    salt = os.urandom(SALT_LEN)
    nonce = os.urandom(NONCE_LEN)
    key = _derive_key(password, salt, n, r, p)
    plaintext = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
    ciphertext = AESGCM(key).encrypt(nonce, plaintext, BACKUP_MAGIC.encode("ascii"))
    return {
        "magic": BACKUP_MAGIC,
        "version": BACKUP_VERSION,
        "kdf": "scrypt",
        "n": n,
        "r": r,
        "p": p,
        "cipher": "aes-256-gcm",
        "salt": _b64e(salt),
        "nonce": _b64e(nonce),
        "ciphertext": _b64e(ciphertext),
    }


def decrypt_backup(envelope: Dict[str, Any], password: str) -> Dict[str, Any]:
    if not isinstance(envelope, dict):
        raise BackupError("Backup file is not a valid HHV backup")
    if envelope.get("magic") != BACKUP_MAGIC:
        raise BackupError("File is not a HashHaven encrypted wallet backup")
    if int(envelope.get("version", 0)) != BACKUP_VERSION:
        raise BackupError("Unsupported backup version")
    if envelope.get("kdf") != "scrypt" or envelope.get("cipher") != "aes-256-gcm":
        raise BackupError("Unsupported backup cryptography")
    try:
        salt = _b64d(envelope["salt"])
        nonce = _b64d(envelope["nonce"])
        ciphertext = _b64d(envelope["ciphertext"])
        n = int(envelope["n"])
        r = int(envelope["r"])
        p = int(envelope["p"])
    except Exception as exc:
        raise BackupError("Backup file is corrupt") from exc
    key = _derive_key(password, salt, n, r, p)
    try:
        plaintext = AESGCM(key).decrypt(nonce, ciphertext, BACKUP_MAGIC.encode("ascii"))
    except Exception as exc:
        raise BackupError("Wrong password or corrupted backup") from exc
    try:
        payload = json.loads(plaintext.decode("utf-8"))
    except Exception as exc:
        raise BackupError("Backup payload is corrupt") from exc
    if not isinstance(payload, dict) or "addresses" not in payload:
        raise BackupError("Backup payload is missing addresses")
    return payload


def save_encrypted_backup(path: str, payload: Dict[str, Any], password: str) -> None:
    envelope = encrypt_backup(payload, password)
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(envelope, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def load_encrypted_backup(path: str, password: str) -> Dict[str, Any]:
    with open(path, "r", encoding="utf-8") as f:
        envelope = json.load(f)
    return decrypt_backup(envelope, password)


def is_encrypted_backup(path: str) -> bool:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return isinstance(data, dict) and data.get("magic") == BACKUP_MAGIC
    except Exception:
        return False


def is_legacy_plaintext_wallet(path: str) -> bool:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict) and data.get("magic") == BACKUP_MAGIC:
            return False
        if isinstance(data, dict) and "addresses" in data:
            return True
        return isinstance(data, list)
    except Exception:
        return False
