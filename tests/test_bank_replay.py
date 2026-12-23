"""Experiment 135. Replay complete and sampled gestures with measured bank offsets."""

from collections import Counter
import unittest

from lab import bank_replay as banks
from lab.ids import RECORDINGS


class BankReplayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = list(banks.trials())

    def test_crossed_returns(self):
        original = [s for n, source, _, s in self.results if n == source]
        crossed = [s for n, source, _, s in self.results if source not in RECORDINGS and n != source]
        self.assertEqual((len(original), len(crossed)), (4, 20))
        for rule in banks.RULES:
            same = sum((s[rule] for s in original), Counter())
            self.assertEqual((same["reference"], same["pairs"]), (1131, 1130))
            total = sum((s[rule] for s in crossed), Counter())
            self.assertEqual(total, Counter({"reference": 4969, "pairs": 4968, "single": 3001,
                                             "missed single": 5, "joins": 13, "immediate": 12,
                                             "before join": 1, "two peaks": 1}))

    def test_sampled_gestures(self):
        sampled = [s for _, source, _, s in self.results if source in RECORDINGS]
        self.assertEqual(len(sampled), 32)
        for rule in banks.RULES:
            total = sum((s[rule] for s in sampled), Counter())
            self.assertEqual((total["reference"], total["one peak"]), (10056, 141))
            self.assertEqual((total["single"], total["missed single"]), (5904, 14))
            self.assertEqual((total["joins"], total["immediate"], total["before join"]), (56, 54, 3))
            self.assertEqual((total["never"], total["extra"], total["switches"]), (0, 0, 0))
            expected = (9840, 28, 75) if rule == "Stable" else (9790, 42, 125)
            self.assertEqual((total["pairs"], total["drops"], total["two peaks"]), expected)

    def test_close_hold_by_phase(self):
        drops = {(n, source, phase): (s["Both"]["drops"], s["Stable"]["drops"])
                 for n, source, phase, s in self.results if s["Both"]["drops"]}
        self.assertEqual(drops, {(2, "local-touch", 0): (24, 15), (2, "local-touch", 1): (16, 11),
                                 (5, "local-touch", 0): (1, 1), (6, "local-touch", 0): (1, 1)})
        gains = {(n, source, phase): s["Stable"]["pairs"] - s["Both"]["pairs"]
                 for n, source, phase, s in self.results if s["Stable"] != s["Both"]}
        self.assertEqual(gains, {(2, "local-touch", 0): 27, (2, "local-touch", 1): 23})
