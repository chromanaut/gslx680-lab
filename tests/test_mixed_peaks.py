"""Experiment 131. Replay joins, threshold crossings and staggered lifts."""

import unittest

from lab import live_pairs, mixed_peaks, peak_support
from lab.distant_probe import grid
from lab.ids import RECORDINGS
from lab.local_noise import samples
from lab.peaks import local_peaks
from lab.rise_probe import proposal, sequence
from lab.rise_tracking import recordings


class MixedPeakTests(unittest.TestCase):
    def test_lite_returns(self):
        for n, start, frames, variants in mixed_peaks.trials():
            current = live_pairs.verify(frames)
            self.assertEqual(variants["Current"], current)
            for rule, results in variants.items():
                with self.subTest(round=n, rule=rule):
                    counts = live_pairs.compare(start, frames, results)
                    pairs = (0, 0, 394, 389, 373, 368)[n - 1]
                    if rule == "Current":
                        pairs = (0, 0, 394, 374, 136, 192)[n - 1]
                    elif rule == "Continue" and n == 4:
                        pairs -= 6
                    self.assertEqual(counts["pairs"], pairs)
                    self.assertEqual(counts["unexpected_pair"], 0)
                    if rule != "Current":
                        self.assertEqual(counts["drops"], 0)
                    # Check the entire sequence including later ID history,
                    # cancellation, Home, pulse decisions and shifts.
                    for i, (old, new) in enumerate(zip(current, results, strict=True)):
                        if old == new:
                            continue
                        self.assertGreaterEqual(i, live_pairs.RETURN)
                        self.assertEqual(old[1:], new[1:])
                        self.assertEqual(old.report[1:], new.report[1:])
                        self.assertEqual(len(old.report[0]), 1)
                        self.assertIn(old.report[0][0], new.report[0])
                        self.assertEqual(len(new.report[0]), 2)
                        self.assertEqual(len(local_peaks(frames[i].samples)), 1)
                    if n >= 3:
                        points = [p.report[0] for p in results[live_pairs.RETURN:]]
                        left = 2 if n == 4 else 1
                        self.assertEqual({min(pair, key=lambda p: p[1][0])[0]
                                          for pair in points if len(pair) == 2}, {left})
                        self.assertEqual([pair for pair in points if pair][-1][0][0], left)
            if n == 5:
                i = next(i for i, f in enumerate(frames) if f.scan == 541)
                self.assertTrue(current[i].extra)
                self.assertEqual(variants["Independent"][i], current[i])

    def test_other_recordings_and_controls(self):
        def unchanged(name, rows):
            self.assertTrue(mixed_peaks.replay(rows, "Current") ==
                            mixed_peaks.replay(rows, "Independent"), name)

        for name, rows in recordings():
            unchanged(name, rows)
        for name in RECORDINGS:
            unchanged(name, [row[-1] for row in samples(name)])
        for name, rows in peak_support.synthetic():
            unchanged(name, rows)

    def test_outside_neighbor_threshold(self):
        drop = grid(62, 63)
        for strength in (63, 64):
            row = proposal(drop, {62: 684, 63: 244, 77: 64, 67: 64, 57: 32, 68: strength})
            rows = sequence(drop, row)
            self.assertEqual([len(mixed_peaks.replay(rows, rule)[6].report[0])
                              for rule in mixed_peaks.RULES], [1, 1, 2, 1 + (strength == 64), 1])

    def test_decline_a_join_that_would_take_the_raw_id(self):
        drop = grid(0, 139)
        left = proposal(drop, {0: 684})
        both = proposal(drop, {62: 300, 0: 244, 10: 64, 15: 64, 5: 32})
        # With no history the raw point on the right keeps ID 1.
        fresh = mixed_peaks.replay(sequence(drop, both), "Independent")
        self.assertEqual(fresh[6].report[0], [(1, (288, 480)), (2, (32, 864))])
        # With the left point already down the pair would give it ID 1.
        join = mixed_peaks.replay(sequence(drop, left, both), "Independent")
        self.assertEqual(join[7].report, ([(1, (288, 480))], False, False))

    def test_home_lift_and_competing_candidates(self):
        drop = grid(0, 139)
        changes = {62: 300, 140: 300, 0: 244, 10: 64, 15: 64, 5: 32}
        both = proposal(drop, changes)
        right = proposal(drop, {62: 300})
        rows = sequence(drop, both, both, right)
        pair, held, one, up, quiet = mixed_peaks.replay(rows, "Independent")[6:11]
        self.assertEqual(pair.report, ([(1, (288, 480)), (2, (32, 864))], True, False))
        self.assertEqual(held.report, pair.report)
        self.assertEqual(one.report, ([(1, (288, 480))], False, False))
        self.assertTrue(up.pulse)
        self.assertFalse(quiet.pulse)
        three = proposal(drop, changes | {139: 244, 134: 64, 124: 64, 129: 32})
        rows = sequence(drop, three)
        self.assertEqual(mixed_peaks.replay(rows, "Independent")[6].report,
                         ([(1, (288, 480))], True, False))
