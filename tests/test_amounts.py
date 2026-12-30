import unittest

import wallet_core as core


class AmountFeeMathTests(unittest.TestCase):
    def test_parse_and_format_roundtrip(self):
        self.assertEqual(core.parse_amount("1"), 100_000_000)
        self.assertEqual(core.parse_amount("0.01000000"), 1_000_000)
        self.assertEqual(core.parse_amount("1.23456789"), 123_456_789)
        self.assertEqual(core.format_amount(123_456_789), "1.23456789")
        self.assertEqual(core.parse_amount("0", allow_zero=True), 0)

    def test_rejects_invalid_amounts(self):
        with self.assertRaises(core.AmountError):
            core.parse_amount("1.123456789")
        with self.assertRaises(core.AmountError):
            core.parse_amount("-1")
        with self.assertRaises(core.AmountError):
            core.parse_amount("0")
        with self.assertRaises(core.AmountError):
            core.parse_amount("abc")
        with self.assertRaises(core.AmountError):
            core.parse_amount("210000001")

    def test_send_totals_fee_on_top(self):
        totals = core.send_totals(100_000_000, 1_000_000, subtract_fee=False, balance_sats=200_000_000)
        self.assertEqual(totals["recipient_sats"], 100_000_000)
        self.assertEqual(totals["debit_sats"], 101_000_000)

    def test_send_totals_subtract_fee(self):
        totals = core.send_totals(100_000_000, 1_000_000, subtract_fee=True, balance_sats=100_000_000)
        self.assertEqual(totals["recipient_sats"], 99_000_000)
        self.assertEqual(totals["debit_sats"], 100_000_000)

    def test_insufficient_funds_and_dust(self):
        with self.assertRaises(core.AmountError):
            core.send_totals(100_000_000, 1_000_000, balance_sats=50_000_000)
        with self.assertRaises(core.AmountError):
            core.send_totals(100, 0)
        with self.assertRaises(core.AmountError):
            core.send_totals(1000, 900, subtract_fee=True)


if __name__ == "__main__":
    unittest.main()
