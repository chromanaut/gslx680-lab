"""Experiment 138. Full-rate tap and lift controls on each reader."""

from collections import Counter
import unittest

from lab import gentle_rate


class GentleRateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.results = {(t.unit, t.startup, t.gesture): (decisions, counts)
                       for t, decisions, counts in gentle_rate.compare()}

    def test_complete_matrix_and_controls(self):
        self.assertEqual(len(self.results), 64)
        for unit, lengths in (("a4", (1, 4, 3, 5, 6, 4)), ("a4lite", (6, 6, 6, 7, 6, 7))):
            for startup in (2, 3, 6, 7):
                for gesture, length in enumerate(lengths, 1):
                    self.assertEqual(len(self.results[unit, startup, gesture][0]), length)
                for control in (7, 8):
                    self.assertEqual(self.results[unit, startup, control], ([], (0, 0, 0)))

    def test_unmodified_recordings(self):
        for unit, expected in (("a4", [(3, 3, 3), (0, 0, 0), (0, 3, 3)]),
                               ("a4lite", [(6, 6, 6), (5, 5, 5), (6, 6, 6)])):
            self.assertEqual([self.results[unit, n, n][1] for n in (2, 3, 6)], expected)

    def test_detections_and_missing_taps(self):
        for unit, taps, scans, missed in (
            ("a4", [4, 6, 9], [14, 20, 28], {"below": 14, "cluster": 6}),
            ("a4lite", [22, 24, 24], [94, 113, 121], {"cluster": 2}),
        ):
            cases = [case for (reader, _, _), case in self.results.items() if reader == unit]
            columns = list(zip(*(counts for _, counts in cases), strict=True))
            self.assertEqual([sum(map(bool, c)) for c in columns], taps)
            self.assertEqual([sum(c) for c in columns], scans)
            failures = Counter()
            for decisions, counts in cases:
                if decisions and not counts[0]:
                    gates = {g for g, _, _ in decisions} - {"below"}
                    self.assertLessEqual(len(gates), 1)
                    failures[next(iter(gates), "below")] += 1
            self.assertEqual(failures, missed)

    def test_two_distinct_onsets(self):
        decisions, counts = self.results["a4", 6, 4]
        self.assertEqual([d[:2] for d in decisions],
                         [("below", 147), ("below", 175), ("cluster", 205),
                          ("cluster", 205), ("below", 137)])
        self.assertEqual(counts, (0, 0, 2))
        for gesture, peak, neighbors, recovered in ((1, 319, (116, 72, 27), 4),
                                                     (5, 344, (86, 63, 53), 5)):
            decisions, counts = self.results["a4lite", 2, gesture]
            self.assertEqual(decisions[0][:2], ("cluster", peak))
            self.assertEqual(decisions[0][2][1:4], neighbors)
            self.assertEqual(counts, (0, recovered, recovered))
