"""Experiment 135. Challenge both simulated lift orders near raw zero."""

import unittest

from lab import bank_replay as banks
from lab.coordinates import GRID


class BankLiftTests(unittest.TestCase):
    def test_mirror(self):
        row = tuple(range(141))
        flipped = banks.mirror(row)
        self.assertEqual(flipped[GRID[0]], GRID[9])
        self.assertEqual(flipped[GRID[-1]], GRID[-10])
        self.assertEqual(flipped[140], 140)
        self.assertEqual(banks.mirror(flipped), list(row))

    def test_transferred_lifts(self):
        self.assertEqual(banks.stress(), {("right", "confirmed"): 12, ("right", "challenges"): 36,
                                         ("left", "confirmed"): 10, ("left", "challenges"): 30,
                                         ("left", "no pair"): 2})
