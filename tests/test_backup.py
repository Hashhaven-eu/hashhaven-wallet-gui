import os
import tempfile
import unittest

import wallet_backup as backup
import wallet_core as core


class BackupRoundtripTests(unittest.TestCase):
    def test_encrypt_decrypt_roundtrip(self):
        kp = core.generate_keypair("main")
        payload = backup.build_payload(
            [{"label": "mining", "address": kp["address"], "wif": kp["wif"], "pubkey": kp["pubkey"]}]
        )
        envelope = backup.encrypt_backup(payload, "correct horse", n=2**10)
        self.assertEqual(envelope["magic"], backup.BACKUP_MAGIC)
        self.assertNotIn(kp["wif"], str(envelope))
        restored = backup.decrypt_backup(envelope, "correct horse")
        self.assertEqual(restored["addresses"][0]["address"], kp["address"])
        self.assertEqual(restored["addresses"][0]["wif"], kp["wif"])

    def test_wrong_password_fails(self):
        payload = backup.build_payload([{"label": "a", "address": "HQbHthpKtfwEkJNe8XGvdtXHWEt9NoT8kK", "wif": ""}])
        envelope = backup.encrypt_backup(payload, "password1", n=2**10)
        with self.assertRaises(backup.BackupError):
            backup.decrypt_backup(envelope, "password2")

    def test_file_roundtrip(self):
        payload = backup.build_payload([{"label": "a", "address": "HQbHthpKtfwEkJNe8XGvdtXHWEt9NoT8kK"}])
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "wallet.hhv")
            backup.save_encrypted_backup(path, payload, "password1")
            self.assertTrue(backup.is_encrypted_backup(path))
            loaded = backup.load_encrypted_backup(path, "password1")
            self.assertEqual(loaded["addresses"][0]["address"], "HQbHthpKtfwEkJNe8XGvdtXHWEt9NoT8kK")

    def test_short_password_rejected(self):
        with self.assertRaises(backup.BackupError):
            backup.validate_password("short")

    def test_node_wallet_bytes_roundtrip(self):
        payload = backup.build_payload([])
        payload = backup.attach_node_wallet_bytes(payload, b"wallet-bytes-example")
        envelope = backup.encrypt_backup(payload, "password1", n=2**10)
        restored = backup.decrypt_backup(envelope, "password1")
        self.assertEqual(backup.extract_node_wallet_bytes(restored), b"wallet-bytes-example")


if __name__ == "__main__":
    unittest.main()
