"""Experiment 169. Compare the four ranked cells before the reference changes."""

import unittest
from itertools import islice

from lab import neighbor_baseline, neighbor_gates, onset_baseline, rebound_shape as shape
from lab.coordinates import THRESHOLD


FLAT = [(0,) * 141] * 21


class ReboundShapeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.missed = list(shape.losses())
        cls.targets = [s for _, s in cls.missed if s.supported]

    def test_real_losses_before_reference_replacement(self):
        gentle = [s for label, s in self.missed if label == "gentle"]
        self.assertEqual(len(gentle), 21)
        self.assertEqual(sum(s.peak < THRESHOLD for s in gentle), 9)
        self.assertEqual([s.scan for s in self.targets], [553, 554, 574])
        tap = [s for label, s in self.missed if label == "tap"]
        self.assertEqual([s.scan for s in tap], list(range(552, 559)))
        self.assertEqual(tap[1], shape.Shape(553, False, False, 369, (-140, -137, -63, -82),
                                            (183, 97, 66, 48), 20))
        self.assertEqual([s.rise[0] for s in tap[2:4]], [198, 1])
        self.assertEqual(self.targets[-1], shape.Shape(574, True, False, 445, (-360, -77, -87, -221),
                                                      (426, 164, 67, 41), 19))

    def test_complete_returns(self):
        for depth in (144, 220):
            rows = onset_baseline.burst(FLAT, 1, neighbor=depth)
            trace = list(shape.shapes(rows, 9))
            self.assertEqual(sum(s.reported for s in trace), 12)
            self.assertEqual(trace[0].raw, (0, 0, 24, 24))
            self.assertEqual(trace[-1].distance, 0)
        self.assertEqual(shape.rebound(FLAT, shape.DEPTHS[0], "full"),
                         neighbor_gates.disturbance(FLAT, (24, 20)))
        with self.assertRaisesRegex(ValueError, "four corrected"):
            list(shape.shapes(FLAT, 9, four=True))

    def test_partial_return_on_recorded_background(self):
        window = next(islice(neighbor_baseline.windows("a4lite"), 9, None))
        rows = shape.rebound(window, shape.DEPTHS[1], "two-step", (0, 24))
        cells = (*neighbor_gates.DROP_CELLS, 52)
        offsets = [tuple(rows[i][c] - window[i][c] for c in cells) for i in (9, 10, 20)]
        self.assertEqual(offsets, [(-312, -238, -208, -192, 0), (-130, -136, -130, -120, 24),
                                   (-130, -136, -130, -120, 0)])
        counts, matches, best = shape.sweep(self.targets, [("a4lite", 10, window)])
        self.assertEqual(sum(n for (_, metric), n in counts.items() if metric == "windows"), 28)
        self.assertEqual(counts["full", "far"], 0)
        self.assertGreater(counts["half", "negative"], 0)
        self.assertGreater(matches[553, "borderline"], 0)
        self.assertEqual(matches[553, "relaxed"], matches[553, "borderline"])
        diffs, timing, _, _, depth, s = best[553, "borderline"]
        self.assertEqual((diffs, timing, depth, s.independent), ((34, 26, 34), "delayed", 520, 20))
        self.assertEqual(matches[574, "borderline"], 0)

    def test_compare_keeps_new_and_continuing_reports_separate(self):
        tap, _, lift = self.targets
        self.assertIsNone(shape.compare(tap, lift))
        self.assertIsNone(shape.compare(tap, tap._replace(peak=THRESHOLD - 1)))
        self.assertIsNone(shape.compare(tap, tap._replace(independent=None)))
        self.assertEqual(shape.compare(tap, tap._replace(independent=19)), "other")
        self.assertEqual(shape.compare(lift, lift._replace(independent=16)), "borderline")
        self.assertEqual(shape.compare(tap, tap._replace(reported=True)), "reported")
