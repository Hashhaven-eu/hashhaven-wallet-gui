"""
High-level HashHaven wallet session used by the Qt and Tk GUIs.

Spending always goes through a local hashhavend JSON-RPC wallet so the GUI
does not construct or broadcast raw transactions with in-process keys.
"""
from __future__ import annotations

import json
import os
import time
from typing import Any, Dict, List, Optional

import wallet_backup as backup
import wallet_core as core
from wallet_rpc import HashHavenRPC, RPCError, rpc_from_settings

APP_DIR_NAME = ".hashhaven-wallet"
SETTINGS_NAME = "settings.json"
LOCAL_WALLET_NAME = "wallet.hhv"
LEGACY_WALLET = os.path.join(os.path.expanduser("~"), ".hashhaven-wallet.json")


def app_dir() -> str:
    path = os.path.join(os.path.expanduser("~"), APP_DIR_NAME)
    os.makedirs(path, exist_ok=True)
    try:
        os.chmod(path, 0o700)
    except OSError:
        pass
    return path


def settings_path() -> str:
    return os.path.join(app_dir(), SETTINGS_NAME)


def local_wallet_path() -> str:
    return os.path.join(app_dir(), LOCAL_WALLET_NAME)


def default_settings() -> Dict[str, Any]:
    return {
        "network": "main",
        "rpc_host": "127.0.0.1",
        "rpc_port": 18766,
        "rpc_user": "",
        "rpc_password": "",
        "rpc_cookie": "",
        "unlock_timeout": 60,
    }


def load_settings() -> Dict[str, Any]:
    path = settings_path()
    data = default_settings()
    if os.path.exists(path):
        with open(path, "r", encoding="utf-8") as f:
            stored = json.load(f)
        if isinstance(stored, dict):
            data.update(stored)
    return data


def save_settings(settings: Dict[str, Any]) -> None:
    path = settings_path()
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(settings, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


class WalletSession:
    def __init__(self, settings: Optional[Dict[str, Any]] = None) -> None:
        self.settings = settings or load_settings()
        self.rpc: Optional[HashHavenRPC] = None
        self.connected = False
        self.chain_info: Dict[str, Any] = {}
        self.wallet_info: Dict[str, Any] = {}
        self.local_entries: List[Dict[str, Any]] = []
        self.local_password: Optional[str] = None
        self.last_error = ""

    @property
    def network(self) -> str:
        return self.settings.get("network", "main")

    def connect(self) -> bool:
        self.last_error = ""
        try:
            self.rpc = rpc_from_settings(self.settings)
            ping = self.rpc.ping()
            self.chain_info = ping.get("chain") or {}
            self.wallet_info = ping.get("wallet") or {}
            self.connected = True
            return True
        except Exception as exc:
            self.rpc = None
            self.connected = False
            self.chain_info = {}
            self.wallet_info = {}
            self.last_error = str(exc)
            return False

    def refresh_wallet_info(self) -> Dict[str, Any]:
        if not self.rpc:
            return {}
        try:
            self.wallet_info = self.rpc.call("getwalletinfo") or {}
        except RPCError:
            pass
        return self.wallet_info

    def encryption_status(self) -> str:
        info = self.wallet_info or {}
        if "unlocked_until" not in info:
            return "unencrypted"
        until = int(info.get("unlocked_until") or 0)
        if until == 0:
            return "locked"
        if until > time.time():
            return "unlocked"
        return "locked"

    def require_rpc(self) -> HashHavenRPC:
        if not self.connected or not self.rpc:
            raise RPCError(
                "Sending and node wallet features need a running HHV node. "
                "Start hashhavend and connect from Settings."
            )
        return self.rpc

    def node_balance_sats(self) -> int:
        return self.require_rpc().get_balance_sats()

    def node_addresses(self) -> List[Dict[str, Any]]:
        rpc = self.require_rpc()
        received = rpc.list_received()
        unspent = []
        try:
            unspent = rpc.call("listunspent", 0) or []
        except RPCError:
            unspent = []
        by_addr: Dict[str, int] = {}
        for utxo in unspent:
            addr = utxo.get("address") or ""
            if not addr:
                continue
            try:
                by_addr[addr] = by_addr.get(addr, 0) + core.parse_amount(
                    utxo.get("amount", 0), allow_zero=True, field="balance"
                )
            except core.AmountError:
                continue
        rows = []
        seen = set()
        for item in received:
            addr = item.get("address", "")
            if not addr or addr in seen:
                continue
            seen.add(addr)
            amount = item.get("amount", 0)
            try:
                sats = core.parse_amount(amount, allow_zero=True, field="balance")
            except core.AmountError:
                sats = 0
            if addr in by_addr:
                sats = by_addr[addr]
            rows.append(
                {
                    "label": item.get("label") or item.get("account") or "",
                    "address": addr,
                    "balance_sats": sats,
                    "txs": item.get("confirmations", ""),
                }
            )
        for addr, sats in by_addr.items():
            if addr not in seen:
                rows.append({"label": "", "address": addr, "balance_sats": sats, "txs": ""})
        if not rows:
            addr = rpc.get_new_address("main")
            rows.append({"label": "main", "address": addr, "balance_sats": 0, "txs": 0})
        return rows

    def transactions(self, count: int = 50) -> List[Dict[str, Any]]:
        return self.require_rpc().list_transactions(count)

    def new_address(self, label: str = "") -> str:
        if self.connected and self.rpc:
            return self.rpc.get_new_address(label)
        kp = core.generate_keypair(self.network)
        entry = {
            "label": label or "main",
            "address": kp["address"],
            "wif": kp["wif"],
            "pubkey": kp["pubkey"],
            "created_at": kp["created_at"],
        }
        self.local_entries.append(entry)
        return kp["address"]

    def validate_destination(self, address: str) -> str:
        address = (address or "").strip()
        if not core.is_valid_hhv_address(address, self.network):
            raise ValueError("Invalid HHV address for the selected network")
        if self.connected and self.rpc:
            info = self.rpc.validate_address(address)
            if not info.get("isvalid", False):
                raise ValueError("Node rejected this address")
        return address

    def prepare_send(
        self,
        address: str,
        amount_text: str,
        fee_text: str,
        *,
        subtract_fee: bool = False,
    ) -> Dict[str, Any]:
        dest = self.validate_destination(address)
        amount_sats = core.parse_amount(amount_text, field="amount")
        fee_sats = core.parse_amount(fee_text, allow_zero=True, field="fee")
        balance = None
        if self.connected and self.rpc:
            try:
                balance = self.rpc.get_balance_sats()
            except Exception:
                balance = None
        totals = core.send_totals(
            amount_sats, fee_sats, subtract_fee=subtract_fee, balance_sats=balance
        )
        totals["address"] = dest
        totals["subtract_fee"] = subtract_fee
        return totals

    def send(self, prepared: Dict[str, Any], comment: str = "") -> str:
        rpc = self.require_rpc()
        status = self.encryption_status()
        if status == "locked":
            raise RPCError("Wallet is locked. Unlock it before sending.")
        fee_sats = int(prepared["fee_sats"])
        if fee_sats > 0:
            rpc.set_tx_fee(fee_sats)
        txid = rpc.send_to_address(
            prepared["address"],
            int(prepared["amount_sats"]),
            comment=comment,
            subtract_fee=bool(prepared.get("subtract_fee")),
        )
        if not txid:
            raise RPCError("Node did not return a transaction id")
        return txid

    def import_wif(self, wif: str, label: str = "imported", rescan: bool = True) -> str:
        address = core.wif_to_address(wif, network=self.network)
        if self.connected and self.rpc:
            self.rpc.import_privkey(wif.strip(), label, rescan)
        else:
            self.local_entries.append(
                {"label": label, "address": address, "wif": wif.strip()}
            )
        return address

    def unlock(self, passphrase: str, timeout: Optional[int] = None) -> None:
        rpc = self.require_rpc()
        rpc.wallet_passphrase(passphrase, timeout or int(self.settings.get("unlock_timeout") or 60))
        self.refresh_wallet_info()

    def lock(self) -> None:
        self.require_rpc().wallet_lock()
        self.refresh_wallet_info()

    def encrypt_node_wallet(self, passphrase: str) -> str:
        backup.validate_password(passphrase)
        return self.require_rpc().encrypt_wallet(passphrase)

    def backup_node_wallet(self, destination: str) -> None:
        self.require_rpc().backup_wallet(destination)

    def save_local_encrypted(self, password: str) -> None:
        payload = backup.build_payload(self.local_entries, network=self.network)
        backup.save_encrypted_backup(local_wallet_path(), payload, password)
        self.local_password = password

    def load_local_encrypted(self, password: str) -> None:
        path = local_wallet_path()
        if not os.path.exists(path):
            self.local_entries = []
            self.local_password = password
            return
        payload = backup.load_encrypted_backup(path, password)
        self.local_entries = list(payload.get("addresses") or [])
        self.local_password = password

    def export_encrypted_backup(self, path: str, password: str) -> None:
        entries = list(self.local_entries)
        payload = backup.build_payload(
            entries,
            network=self.network,
            extra={"note": "Encrypted HHV backup. May include node wallet.dat bytes and GUI-held keys."},
        )
        if self.connected and self.rpc:
            tmp = path + ".wallet.dat.tmp"
            try:
                self.rpc.backup_wallet(tmp)
                with open(tmp, "rb") as f:
                    payload = backup.attach_node_wallet_bytes(payload, f.read())
            finally:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
        backup.save_encrypted_backup(path, payload, password)

    def restore_encrypted_backup(self, path: str, password: str, import_to_node: bool = True) -> int:
        payload = backup.load_encrypted_backup(path, password)
        restored = list(payload.get("addresses") or [])
        self.local_entries = restored
        self.local_password = password
        wallet_bytes = backup.extract_node_wallet_bytes(payload)
        if wallet_bytes:
            restored_dat = path + ".wallet.dat"
            with open(restored_dat, "wb") as f:
                f.write(wallet_bytes)
            try:
                os.chmod(restored_dat, 0o600)
            except OSError:
                pass
        imported = 0
        if import_to_node and self.connected and self.rpc:
            for item in restored:
                wif = item.get("wif") or ""
                if not wif:
                    continue
                self.rpc.import_privkey(wif, item.get("label") or "restored", False)
                imported += 1
            if imported:
                try:
                    self.rpc.call("rescanblockchain")
                except RPCError:
                    try:
                        # Older nodes rescan as part of importprivkey; ignore if unavailable.
                        pass
                    except Exception:
                        pass
        return len(restored)

    def migrate_legacy_plaintext(self, password: str) -> int:
        if not os.path.exists(LEGACY_WALLET):
            return 0
        entries = core.load_wallet(LEGACY_WALLET)
        if not entries:
            return 0
        self.local_entries.extend(entries)
        self.save_local_encrypted(password)
        bak = LEGACY_WALLET + ".migrated"
        os.replace(LEGACY_WALLET, bak)
        try:
            os.chmod(bak, 0o600)
        except OSError:
            pass
        return len(entries)

    def explorer_balance(self, address: str) -> Dict[str, Any]:
        return core.fetch_address_info(address)
