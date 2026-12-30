"""
Bitcoin/Ravencoin-style JSON-RPC client for hashhavend / neuraid.

RPC credentials and wallet passphrases are never written to logs by this module.
"""
from __future__ import annotations

import json
import os
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse

import requests

from wallet_core import format_amount, network_params, parse_amount


class RPCError(RuntimeError):
    def __init__(self, message: str, code: Optional[int] = None):
        super().__init__(message)
        self.code = code


def default_cookie_paths(network: str = "main") -> List[str]:
    home = os.path.expanduser("~")
    params_dir = {
        "main": "",
        "test": "testnet7",
        "regtest": "regtest",
    }.get(network, "")
    roots = [
        os.path.join(home, ".neurai"),
        os.path.join(home, ".hashhaven"),
        os.path.join(os.environ.get("APPDATA", ""), "Neurai") if os.name == "nt" else "",
    ]
    paths = []
    for root in roots:
        if not root:
            continue
        if params_dir:
            paths.append(os.path.join(root, params_dir, ".cookie"))
        else:
            paths.append(os.path.join(root, ".cookie"))
    return paths


def read_cookie(path: str) -> Tuple[str, str]:
    with open(path, "r", encoding="utf-8") as f:
        raw = f.read().strip()
    if ":" not in raw:
        raise RPCError("RPC cookie file is malformed")
    user, password = raw.split(":", 1)
    return user, password


class HashHavenRPC:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: Optional[int] = None,
        user: str = "",
        password: str = "",
        network: str = "main",
        timeout: int = 30,
        cookie_path: str = "",
    ) -> None:
        self.network = network
        self.host = host or "127.0.0.1"
        self.port = int(port or network_params(network)["rpc_port"])
        self.user = user
        self.password = password
        self.timeout = timeout
        self.cookie_path = cookie_path
        self._id = 0
        if (not self.user or not self.password) and cookie_path:
            self.user, self.password = read_cookie(cookie_path)
        elif not self.user or not self.password:
            for candidate in default_cookie_paths(network):
                if os.path.isfile(candidate):
                    try:
                        self.user, self.password = read_cookie(candidate)
                        self.cookie_path = candidate
                        break
                    except Exception:
                        continue

    @property
    def url(self) -> str:
        return f"http://{self.host}:{self.port}/"

    def call(self, method: str, *params: Any) -> Any:
        self._id += 1
        payload = {"jsonrpc": "1.0", "id": self._id, "method": method, "params": list(params)}
        try:
            response = requests.post(
                self.url,
                data=json.dumps(payload),
                auth=(self.user, self.password) if self.user or self.password else None,
                headers={"Content-Type": "application/json"},
                timeout=self.timeout,
            )
        except requests.RequestException as exc:
            raise RPCError(f"Cannot connect to HHV node at {self.host}:{self.port}") from exc
        if response.status_code == 401:
            raise RPCError("RPC authentication failed")
        try:
            body = response.json()
        except ValueError as exc:
            raise RPCError(f"Node returned a non-JSON response ({response.status_code})") from exc
        if body.get("error"):
            err = body["error"]
            if isinstance(err, dict):
                raise RPCError(err.get("message") or str(err), err.get("code"))
            raise RPCError(str(err))
        if response.status_code >= 400:
            raise RPCError(f"RPC HTTP {response.status_code}")
        return body.get("result")

    def ping(self) -> Dict[str, Any]:
        info = self.call("getblockchaininfo")
        wallet = {}
        try:
            wallet = self.call("getwalletinfo") or {}
        except RPCError:
            wallet = {}
        return {"chain": info, "wallet": wallet}

    def get_balance_sats(self) -> int:
        bal = self.call("getbalance")
        return parse_amount(bal, allow_zero=True, field="balance")

    def get_new_address(self, label: str = "") -> str:
        if label:
            return self.call("getnewaddress", label)
        return self.call("getnewaddress")

    def validate_address(self, address: str) -> Dict[str, Any]:
        return self.call("validateaddress", address) or {}

    def list_transactions(self, count: int = 50) -> List[Dict[str, Any]]:
        return self.call("listtransactions", "*", count) or []

    def list_received(self) -> List[Dict[str, Any]]:
        return self.call("listreceivedbyaddress", 0, True) or []

    def set_tx_fee(self, fee_per_kb_sats: int) -> None:
        self.call("settxfee", format_amount(fee_per_kb_sats))

    def send_to_address(
        self,
        address: str,
        amount_sats: int,
        *,
        comment: str = "",
        subtract_fee: bool = False,
    ) -> str:
        amount = format_amount(amount_sats)
        return self.call(
            "sendtoaddress",
            address,
            amount,
            comment,
            "",
            bool(subtract_fee),
        )

    def import_privkey(self, wif: str, label: str = "", rescan: bool = False) -> None:
        # Label and rescan only; never include the WIF in raised errors.
        try:
            self.call("importprivkey", wif, label, rescan)
        except RPCError as exc:
            raise RPCError(f"Could not import private key: {exc}", exc.code) from None

    def backup_wallet(self, destination: str) -> None:
        self.call("backupwallet", destination)

    def encrypt_wallet(self, passphrase: str) -> str:
        try:
            return self.call("encryptwallet", passphrase) or ""
        except RPCError as exc:
            raise RPCError(str(exc), exc.code) from None

    def wallet_passphrase(self, passphrase: str, timeout: int = 60) -> None:
        try:
            self.call("walletpassphrase", passphrase, int(timeout))
        except RPCError as exc:
            raise RPCError("Could not unlock wallet (wrong passphrase or node error)", exc.code) from None

    def wallet_lock(self) -> None:
        self.call("walletlock")

    def wallet_passphrase_change(self, old: str, new: str) -> None:
        try:
            self.call("walletpassphrasechange", old, new)
        except RPCError as exc:
            raise RPCError("Could not change wallet passphrase", exc.code) from None

    def dump_privkey_forbidden(self) -> None:
        raise RPCError("Refusing to dump private keys through the GUI")


def rpc_from_settings(settings: Dict[str, Any]) -> HashHavenRPC:
    network = settings.get("network", "main")
    return HashHavenRPC(
        host=settings.get("rpc_host", "127.0.0.1"),
        port=int(settings.get("rpc_port") or network_params(network)["rpc_port"]),
        user=settings.get("rpc_user", ""),
        password=settings.get("rpc_password", ""),
        network=network,
        cookie_path=settings.get("rpc_cookie", ""),
    )


def parse_rpc_url(url: str) -> Dict[str, Any]:
    parsed = urlparse(url)
    return {
        "rpc_host": parsed.hostname or "127.0.0.1",
        "rpc_port": parsed.port,
        "rpc_user": parsed.username or "",
        "rpc_password": parsed.password or "",
    }
