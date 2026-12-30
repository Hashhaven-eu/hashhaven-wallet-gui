"""
HashHaven Coin (HHV) wallet core.

Address encoding, amount/fee math, explorer lookups, and local key helpers.
Private keys are never logged by this module.
"""
from __future__ import annotations

import hashlib
import json
import os
import time
from decimal import Decimal, InvalidOperation, ROUND_DOWN
from typing import Any, Dict, List, Optional, Tuple

import requests

# HHV / Neurai Base58Check prefixes
NETWORKS = {
    "main": {
        "pubkey_prefix": 40,   # H...
        "script_prefix": 100,  # h...
        "wif_prefix": 128,
        "rpc_port": 18766,
        "explorer": "https://hashhaven.eu/explorer/hhv",
        "explorer_api": "https://hashhaven.eu/explorer/hhv/api",
    },
    "test": {
        "pubkey_prefix": 127,  # t...
        "script_prefix": 196,
        "wif_prefix": 239,
        "rpc_port": 28766,
        "explorer": "",
        "explorer_api": "",
    },
    "regtest": {
        "pubkey_prefix": 127,
        "script_prefix": 196,
        "wif_prefix": 239,
        "rpc_port": 38766,
        "explorer": "",
        "explorer_api": "",
    },
}

PUBKEY_ADDRESS_PREFIX = NETWORKS["main"]["pubkey_prefix"]
SCRIPT_ADDRESS_PREFIX = NETWORKS["main"]["script_prefix"]
WIF_PREFIX = NETWORKS["main"]["wif_prefix"]
EXPLORER_API_BASE = NETWORKS["main"]["explorer_api"]

COIN = 100_000_000
DECIMALS = 8
MAX_MONEY = 210_000_000 * COIN
DUST_SATS = 546
DEFAULT_FEE_HHV = "0.01000000"

BASE58_ALPHABET = "123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz"


class AmountError(ValueError):
    """Raised when an HHV amount or fee cannot be parsed or is out of range."""


def network_params(network: str = "main") -> Dict[str, Any]:
    key = (network or "main").strip().lower()
    if key in ("mainnet", "hhv"):
        key = "main"
    if key in ("testnet",):
        key = "test"
    if key not in NETWORKS:
        raise ValueError(f"Unknown network: {network}")
    return NETWORKS[key]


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


def generate_keypair(network: str = "main") -> Dict[str, str]:
    """Generate a compressed secp256k1 keypair for the selected network."""
    ecdsa = _get_ecdsa_module()
    params = network_params(network)
    sk = ecdsa.SigningKey.generate(curve=ecdsa.SECP256k1)
    vk = sk.get_verifying_key()
    x = vk.pubkey.point.x()
    y = vk.pubkey.point.y()
    prefix = b"\x02" if (y % 2 == 0) else b"\x03"
    compressed_pubkey = prefix + x.to_bytes(32, "big")
    address = b58check_encode(params["pubkey_prefix"], hash160(compressed_pubkey))
    wif = b58check_encode(params["wif_prefix"], sk.to_string() + b"\x01")
    return {
        "address": address,
        "wif": wif,
        "pubkey": compressed_pubkey.hex(),
        "created_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "network": network if network in NETWORKS else "main",
    }


def decode_wif(wif: str, network: Optional[str] = None) -> Tuple[bytes, str]:
    """Return (secret_bytes, network_name). Does not log the key."""
    raw = b58decode(wif.strip())
    if len(raw) < 37:
        raise ValueError("Invalid WIF length")
    body, chk = raw[:-4], raw[-4:]
    if double_sha256(body)[:4] != chk:
        raise ValueError("Invalid WIF checksum")
    prefix = body[0]
    matched = None
    for name, params in NETWORKS.items():
        if params["wif_prefix"] == prefix:
            matched = name
            break
    if matched is None:
        raise ValueError("Unexpected WIF prefix")
    if network and network_params(network)["wif_prefix"] != prefix:
        raise ValueError("WIF does not match the selected network")
    priv = body[1:33]
    if len(priv) != 32:
        raise ValueError("Invalid WIF payload")
    return priv, matched


def wif_to_address(wif: str, network: Optional[str] = None) -> str:
    """Derive the compressed address for a WIF string."""
    ecdsa = _get_ecdsa_module()
    priv, matched = decode_wif(wif, network=network)
    params = network_params(network or matched)
    sk = ecdsa.SigningKey.from_string(priv, curve=ecdsa.SECP256k1)
    vk = sk.get_verifying_key()
    x = vk.pubkey.point.x()
    y = vk.pubkey.point.y()
    prefix = b"\x02" if (y % 2 == 0) else b"\x03"
    compressed_pubkey = prefix + x.to_bytes(32, "big")
    return b58check_encode(params["pubkey_prefix"], hash160(compressed_pubkey))


def decode_address(addr: str) -> Optional[Dict[str, Any]]:
    """Decode a Base58Check address. Returns None if checksum/length is invalid."""
    addr = (addr or "").strip()
    if not addr or len(addr) < 26 or len(addr) > 36:
        return None
    try:
        raw = b58decode(addr)
    except Exception:
        return None
    if len(raw) != 25:
        return None
    body, chk = raw[:-4], raw[-4:]
    if double_sha256(body)[:4] != chk:
        return None
    prefix = body[0]
    payload = body[1:]
    for name, params in NETWORKS.items():
        if prefix == params["pubkey_prefix"]:
            return {"network": name, "kind": "p2pkh", "prefix": prefix, "hash": payload.hex()}
        if prefix == params["script_prefix"]:
            return {"network": name, "kind": "p2sh", "prefix": prefix, "hash": payload.hex()}
    return None


def is_valid_hhv_address(addr: str, network: str = "main") -> bool:
    info = decode_address(addr)
    if not info:
        return False
    wanted = network_params(network)
    # test and regtest share prefixes
    if network_params(info["network"])["pubkey_prefix"] != wanted["pubkey_prefix"]:
        return False
    return True


def parse_amount(value: Any, *, allow_zero: bool = False, field: str = "amount") -> int:
    """Parse an HHV amount into integer satoshis (1 HHV = 1e8)."""
    if value is None:
        raise AmountError(f"Missing {field}")
    if isinstance(value, bool):
        raise AmountError(f"Invalid {field}")
    if isinstance(value, float):
        text = f"{value:.8f}"
    else:
        text = str(value).strip().replace(",", "")
    if not text:
        raise AmountError(f"Missing {field}")
    try:
        dec = Decimal(text)
    except (InvalidOperation, ValueError) as exc:
        raise AmountError(f"Invalid {field}") from exc
    if not dec.is_finite():
        raise AmountError(f"Invalid {field}")
    if dec < 0:
        raise AmountError(f"{field.capitalize()} cannot be negative")
    quantized = dec.quantize(Decimal("0.00000001"), rounding=ROUND_DOWN)
    if quantized != dec:
        raise AmountError(f"{field.capitalize()} has more than {DECIMALS} decimal places")
    sats = int(quantized * COIN)
    if sats == 0 and not allow_zero:
        raise AmountError(f"{field.capitalize()} must be greater than zero")
    if sats > MAX_MONEY:
        raise AmountError(f"{field.capitalize()} exceeds the maximum money supply")
    return sats


def format_amount(sats: int) -> str:
    sign = "-" if sats < 0 else ""
    sats = abs(int(sats))
    return f"{sign}{sats // COIN}.{sats % COIN:08d}"


def send_totals(
    amount_sats: int,
    fee_sats: int,
    *,
    subtract_fee: bool = False,
    balance_sats: Optional[int] = None,
) -> Dict[str, int]:
    """Compute debit/credit totals for a send. All values are satoshis."""
    if amount_sats <= 0:
        raise AmountError("Amount must be greater than zero")
    if fee_sats < 0:
        raise AmountError("Fee cannot be negative")
    if subtract_fee:
        recipient = amount_sats - fee_sats
        debit = amount_sats
        if recipient < DUST_SATS:
            raise AmountError("Amount after fee is below the dust limit")
    else:
        recipient = amount_sats
        debit = amount_sats + fee_sats
        if recipient < DUST_SATS:
            raise AmountError("Amount is below the dust limit")
    if debit > MAX_MONEY:
        raise AmountError("Total exceeds the maximum money supply")
    if balance_sats is not None and debit > balance_sats:
        raise AmountError("Insufficient funds for amount plus fee")
    return {
        "amount_sats": amount_sats,
        "fee_sats": fee_sats,
        "recipient_sats": recipient,
        "debit_sats": debit,
    }


def fetch_network_summary(timeout: int = 8) -> Dict[str, Any]:
    r = requests.get(f"{EXPLORER_API_BASE}/summary", timeout=timeout)
    r.raise_for_status()
    return r.json()


def fetch_address_info(address: str, timeout: int = 10) -> Dict[str, Any]:
    r = requests.get(f"{EXPLORER_API_BASE}/address/{address.strip()}", timeout=timeout)
    r.raise_for_status()
    return r.json()


def load_wallet(path: str) -> List[Dict[str, str]]:
    """Load a legacy plaintext JSON wallet (addresses only; callers must not log WIFs)."""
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
    """Write a legacy JSON wallet. Prefer encrypted backups for anything with keys."""
    payload = {
        "coin": "HHV",
        "network": "mainnet",
        "updated_at": time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime()),
        "addresses": entries,
    }
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
