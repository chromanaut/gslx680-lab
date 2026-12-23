"""Experiment 127. Only filter secondary peaks on accepted recovered scans."""

from collections import Counter
import unittest

from lab.peak_support import RULES, compare, pairs, spikes, synthetic, unchanged
from lab.rise_tracking import Audit, predictions, recordings


class PeakSupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = {name: compare(rows) for name, rows in synthetic()}

    def test_keep_leader_and_release(self):
        for name, rows in synthetic():
            with self.subTest(name=name):
                variants = self.cases[name]
                self.assertEqual(variants["All"], list(predictions(rows)))
                for rule, frames in variants.items():
                    for old, new in zip(variants["All"], frames, strict=True):
                        # Only contact slots and cancellation can change.
                        self.assertEqual(new[1:], old[1:])
                        self.assertEqual(new.report[1], old.report[1])
                    self.assertFalse(frames[-1].pulse)
        for name in ("center and corner", "center and both corners", "all shifted", "shared"):
            frames = self.cases[name]["Separate"]
            self.assertEqual(frames[6].report, ([(1, (288, 480))], False, False))
            self.assertTrue(frames[7].pulse)
        self.assertFalse(self.cases["stronger spike"]["Separate"][6].extra)

    def test_support_may_come_from_different_neighbors(self):
        def counts(name):
            return [len(self.cases[name][rule][6].report[0]) for rule in RULES]

        self.assertEqual(counts("all shifted"), [2, 1, 2, 1, 1, 1])
        self.assertEqual(counts("shared"), [2, 1, 2, 2, 1, 1])
        self.assertEqual(counts("separate"), [2, 1, 2, 2, 2, 1])
        self.assertEqual(counts("below 24"), [2, 1, 2, 2, 1, 1])

    def test_order_ids_and_home(self):
        frames = self.cases["swapped"]["Separate"]
        pair = [(1, (32, 864)), (2, (288, 480))]
        self.assertEqual(frames[6].report, (pair, False, False))
        self.assertEqual(frames[7].report, (pair, True, False))
        self.assertEqual(frames[8].report, (pair[1:], False, False))
        self.assertEqual(self.cases["skip second"]["Separate"][6].report,
                         ([(1, (288, 480)), (2, (608, 32))], False, False))

    def test_ambiguity_and_more_than_two_supported_peaks_still_cancel(self):
        frames = self.cases["ambiguous lift"]["Separate"]
        self.assertEqual(frames[7].report, ([], False, True))
        self.assertEqual(frames[8].report, ([(1, (288, 480))], False, False))
        three = self.cases["three supported"]["Separate"]
        self.assertEqual(three[6].report, ([], False, True))
        self.assertEqual([f.pulse for f in three[6:]], [True, True, False])

    def test_original_reports(self):
        self.assertEqual(unchanged(), Audit(runs=34, scans=34850, ordinary=1020, extra=32,
                                            releases=70, recovered=4, extended=6))

    def test_single_spike_sweep(self):
        counts = Counter()
        shared = []
        for name, rows in recordings():
            for scan, c, variants in spikes(rows):
                counts["trials"] += 1
                counts.update(rule for rule, points in variants.items() if len(points) > 1)
                if len(variants["Each"]) > 1:
                    shared.append((name, scan, c))
        self.assertEqual(counts, Counter(trials=4191, All=4113, Three=3, Each=3))
        self.assertEqual(shared, [("94/6", 611, 76), ("96/2", 620, 61), ("121/3", 603, 63)])

    def test_raw_and_masked_pair_shapes(self):
        total = Counter()
        for _, counts in pairs():
            total.update(counts)
        self.assertEqual(total, Counter(raw=3470, pairs=1257, rejected=29, All=1217,
                                        Three=1217, Each=1202, Separate=1202, Strict=1161))
