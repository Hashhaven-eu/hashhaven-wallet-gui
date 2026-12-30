import unittest

import wallet_core as core


class AddressValidationTests(unittest.TestCase):
    def test_generated_mainnet_address_is_valid(self):
        kp = core.generate_keypair("main")
        self.assertTrue(kp["address"].startswith("H"))
        self.assertTrue(core.is_valid_hhv_address(kp["address"], "main"))
        self.assertEqual(core.wif_to_address(kp["wif"], "main"), kp["address"])

    def test_generated_regtest_address_is_valid(self):
        kp = core.generate_keypair("regtest")
        self.assertTrue(core.is_valid_hhv_address(kp["address"], "regtest"))
        self.assertFalse(core.is_valid_hhv_address(kp["address"], "main"))

    def test_known_burn_address(self):
        self.assertTrue(core.is_valid_hhv_address("HQbHthpKtfwEkJNe8XGvdtXHWEt9NoT8kK", "main"))

    def test_rejects_bad_checksum_and_wrong_prefix(self):
        self.assertFalse(core.is_valid_hhv_address("HQbHthpKtfwEkJNe8XGvdtXHWEt9NoT8kX", "main"))
        self.assertFalse(core.is_valid_hhv_address("1BoatSLRHtKNngkdXEeobR76b53LETtpyT", "main"))
        self.assertFalse(core.is_valid_hhv_address("", "main"))
        self.assertFalse(core.is_valid_hhv_address("H" * 20, "main"))

    def test_decode_p2pkh(self):
        info = core.decode_address("HQbHthpKtfwEkJNe8XGvdtXHWEt9NoT8kK")
        self.assertIsNotNone(info)
        self.assertEqual(info["kind"], "p2pkh")
        self.assertEqual(info["network"], "main")


if __name__ == "__main__":
    unittest.main()
