"""Optional live RPC send test. Skipped unless HHV_RPC_TEST=1."""
import os
import unittest

from wallet_rpc import HashHavenRPC
from wallet_session import WalletSession


@unittest.skipUnless(os.environ.get("HHV_RPC_TEST") == "1", "live node test")
class LiveRegtestSendTests(unittest.TestCase):
    def setUp(self):
        self.settings = {
            "network": os.environ.get("HHV_NETWORK", "regtest"),
            "rpc_host": os.environ.get("HHV_RPC_HOST", "127.0.0.1"),
            "rpc_port": int(os.environ.get("HHV_RPC_PORT", "38766")),
            "rpc_user": os.environ.get("HHV_RPC_USER", "hhv"),
            "rpc_password": os.environ.get("HHV_RPC_PASSWORD", "hhvtest"),
            "rpc_cookie": "",
            "unlock_timeout": 60,
        }
        self.session = WalletSession(self.settings)
        self.assertTrue(self.session.connect(), self.session.last_error)

    def test_send_and_history(self):
        rpc = self.session.require_rpc()
        dest = rpc.get_new_address("pytest-dest")
        prepared = self.session.prepare_send(dest, "1.25", "0.01")
        txid = self.session.send(prepared, "pytest")
        self.assertEqual(len(txid), 64)
        history = self.session.transactions(20)
        self.assertTrue(any(tx.get("txid") == txid for tx in history))


if __name__ == "__main__":
    unittest.main()
