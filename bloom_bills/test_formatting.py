"""Coverage for formatting.py: the compact currency ladder and the round clock.

Both helpers render numbers the player reads under time pressure on a 320px
canvas, so the contract is exact: short-scale suffixes up to Dc, a scientific
fallback past that, and a clock that rounds up so 0:00 can only mean expired.
"""

import unittest

from .formatting import clock, fmt


class CurrencyFormatTests(unittest.TestCase):
    def test_small_amounts_stay_plain(self):
        self.assertEqual(fmt(0), "0")
        self.assertEqual(fmt(15), "15")
        self.assertEqual(fmt(9999), "9999")
        self.assertEqual(fmt(10000), "10K")

    def test_thousands_and_millions(self):
        self.assertEqual(fmt(12345), "12.34K")
        self.assertEqual(fmt(1500000), "1.5M")
        self.assertEqual(fmt(999999), "999.99K")

    def test_negative_amounts_carry_the_sign(self):
        # Amounts under 10K stay plain, positive or negative; the suffix
        # ladder only starts at five digits.
        self.assertEqual(fmt(-15), "-15")
        self.assertEqual(fmt(-2500), "-2500")
        self.assertEqual(fmt(-12345), "-12.34K")

    def test_game_scale_amounts_read_exactly(self):
        # The eighth bill, as shown on the summary screen.
        self.assertEqual(fmt(300 * 5 ** 7), "23.43M")
        self.assertEqual(fmt(10 ** 9), "1B")

    def test_the_suffix_ladder_tops_out_at_decillion(self):
        self.assertEqual(fmt(10 ** 33), "1Dc")

    def test_scientific_fallback_past_the_suffixes(self):
        self.assertEqual(fmt(10 ** 36), "1e36")
        self.assertEqual(fmt(123 * 10 ** 34), "1.23e36")

    def test_floats_are_truncated_to_whole_dollars(self):
        self.assertEqual(fmt(15.9), "15")


class ClockFormatTests(unittest.TestCase):
    def test_minutes_and_seconds(self):
        self.assertEqual(clock(45), "0:45")
        self.assertEqual(clock(60), "1:00")
        self.assertEqual(clock(605), "10:05")

    def test_fractional_seconds_round_up(self):
        # A countdown must never show 0:00 while time remains, so fractional
        # seconds round up: 59.1s reads as 1:00, 0.2s reads as 0:01.
        self.assertEqual(clock(0.2), "0:01")
        self.assertEqual(clock(59.1), "1:00")

    def test_zero_and_negative_mean_expired(self):
        self.assertEqual(clock(0), "0:00")
        self.assertEqual(clock(-5), "0:00")
