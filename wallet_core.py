"""
HashHaven Coin (HHV) Wallet Core
- Pure-Python key generation producing valid HHV mainnet P2PKH addresses (prefix 40 -> 'H...')
- WIF export/import (secret key prefix 128 / 0x80)
- Live balance & transaction history lookup via HashHaven Explorer API
- Optional local JSON wallet save/load
"""
from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from typing import Any, Dict, List, Optional, Tuple

import requests

# HHV Mainnet Base58Check prefixes (Neurai fork)
PUBKEY_ADDRESS_PREFIX = 40   # produces 'H...' addresses
WIF_PREFIX = 128             # standard mainnet WIF (0x80)
EXPLORER_API_BASE = "https://hashhaven.eu/explorer/hhv/api"

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


def b58encode(b: bytes) -> str:
    n = int.from_bytes(b, "big")
    out = []
    while n > 0:
        n, r = divmod(n, 58)
        out.append(BASE58_ALPHABET[r])
    pad = 0
    for byte in b:
        if byte == 0:
            pad += 1
        else:
            break
    return ("1" * pad) + "".join(reversed(out))


def b58decode(s: str) -> bytes:
    n = 0
    for ch in s:
        n = n * 58 + BASE58_ALPHABET.index(ch)
    pad = 0
    for ch in s:
        if ch == "1":
            pad += 1
        else:
            break
    raw = n.to_bytes((n.bit_length() + 7) // 8, "big") if n > 0 else b""
    return (b"\x00" * pad) + raw


def double_sha256(data: bytes) -> bytes:
    return hashlib.sha256(hashlib.sha256(data).digest()).digest()


def b58check_encode(prefix: int, payload: bytes) -> str:
    raw = bytes([prefix]) + payload
    return b58encode(raw + double_sha256(raw)[:4])


def hash160(data: bytes) -> bytes:
    sha = hashlib.sha256(data).digest()
    h = hashlib.new("ripemd160")
    h.update(sha)
    return h.digest()


def _get_ecdsa_module():
    try:
        import ecdsa
        return ecdsa
    except ImportError as exc:
        raise RuntimeError(
            "Missing 'ecdsa' package. Run: pip install -r requirements.txt"
        ) from exc


def generate_keypair() -> Dict[str, str]:
    """Generate a new compressed secp256k1 keypair, HHV address ('H...'), and WIF."""
    ecdsa = _get_ecdsa_module()
    sk = ecdsa.SigningKey.generate(curve=ecdsa.SECP256k1)
    vk = sk.get_verifying_key()
    x = vk.pubkey.point.x()
    y = vk.pubkey.point.y()
    prefix = b"\x02" if (y % 2 == 0) else b"\x03"
    compressed_pubkey = prefix + x.to_bytes(32, "big")
    address = b58check_encode(PUBKEY_ADDRESS_PREFIX, hash160(compressed_pubkey))
    wif = b58check_encode(WIF_PREFIX, sk.to_string() + b"\x01")
    return {
        "address": address,
        "wif": wif,
        "pubkey": compressed_pubkey.hex(),
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
    }


def wif_to_address(wif: str) -> str:
    """Derive compressed HHV address ('H...') from a mainnet WIF string."""
    ecdsa = _get_ecdsa_module()
    raw = b58decode(wif.strip())
    if len(raw) < 37:
        raise ValueError("Invalid WIF length")
    body, chk = raw[:-4], raw[-4:]
    if double_sha256(body)[:4] != chk:
        raise ValueError("Invalid WIF checksum")
    if body[0] != WIF_PREFIX:
        raise ValueError("Unexpected WIF prefix")
    priv = body[1:33]
    sk = ecdsa.SigningKey.from_string(priv, curve=ecdsa.SECP256k1)
    vk = sk.get_verifying_key()
    x = vk.pubkey.point.x()
    y = vk.pubkey.point.y()
    prefix = b"\x02" if (y % 2 == 0) else b"\x03"
    compressed_pubkey = prefix + x.to_bytes(32, "big")
    return b58check_encode(PUBKEY_ADDRESS_PREFIX, hash160(compressed_pubkey))


def is_valid_hhv_address(addr: str) -> bool:
    addr = addr.strip()
    if not addr.startswith("H") or len(addr) < 26 or len(addr) > 36:
        return False
    try:
        raw = b58decode(addr)
        if len(raw) != 25:
            return False
        body, chk = raw[:-4], raw[-4:]
        return body[0] == PUBKEY_ADDRESS_PREFIX and double_sha256(body)[:4] == chk
    except Exception:
        return False


def fetch_network_summary(timeout: int = 8) -> Dict[str, Any]:
    r = requests.get(f"{EXPLORER_API_BASE}/summary", timeout=timeout)
    r.raise_for_status()
    return r.json()


def fetch_address_info(address: str, timeout: int = 10) -> Dict[str, Any]:
    r = requests.get(f"{EXPLORER_API_BASE}/address/{address.strip()}", timeout=timeout)
    r.raise_for_status()
    return r.json()


def load_wallet(path: str) -> List[Dict[str, str]]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    if isinstance(data, dict) and "addresses" in data:
        return list(data["addresses"])
    if isinstance(data, list):
        return data
    return []


def save_wallet(path: str, entries: List[Dict[str, str]]) -> None:
    payload = {
        "coin": "HHV",
        "network": "mainnet",
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "addresses": entries,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
