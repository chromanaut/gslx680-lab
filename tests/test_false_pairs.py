"""Experiment 143. Separate false second touches from recovery on recorded pairs."""

import unittest

from lab import clear_history, false_pairs, pair_controls, slow_lifts
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.peaks import screen


class FalsePairTests(unittest.TestCase):
    def test_disturbances(self):
        totals = false_pairs.stress()
        expected = {
            "Corner": (66, 0, 0, 0),
            "Bottom": (66, 66, 0, 0),
            "Two neighbors": (66, 66, 0, 33),
        }
        for variant, cases in expected.items():
            for rule, false in zip(false_pairs.RULES, cases, strict=True):
                counts = totals[variant, rule]
                self.assertEqual(counts["cases"], 240)
                self.assertEqual(counts["false"], false)
                self.assertEqual(counts["scans"], false if variant == "Corner" else 3 * false)
                self.assertEqual((counts["switches"], counts["lingering"]), (0, 0))

    def test_masked_lift(self):
        for counts in pair_controls.subsets().values():
            self.assertEqual(counts["confirmed"], 128)
            self.assertEqual((counts["lost ID"], counts["extended"]), (0, 0))

    def test_live_joins(self):
        expected = {"Open": 15, "Prior": 14, "Nearby": 1, "Spread": 15}
        runs = list(starts("secondary-pairs-a4lite"))[1::2]
        for n, (start, frames) in enumerate(runs, 1):
            rows = [f.samples for f in frames]
            base = clear_history.replay(rows, "Grow4")
            for rule, outputs in false_pairs.compare(rows):
                added = 0
                for f, a, b in zip(frames, base, outputs, strict=True):
                    if len(a.report[0]) < len(b.report[0]):
                        self.assertEqual(len(screen(reference_values(start, f))[1]), 2)
                        added += 1
                self.assertEqual(added, (0, 0, 0, expected[rule], 237, 176)[n - 1])

    def test_center_and_bottom(self):
        runs = list(starts("slow-pairs-a4lite"))[1::2]
        for (start, frames), pairs in zip(runs, (169, 189, 0), strict=True):
            for rule, outputs in false_pairs.compare([f.samples for f in frames]):
                counts = slow_lifts.score(start, frames, outputs)
                self.assertEqual(counts["both"], pairs)
                self.assertFalse(counts["switch"] or counts["extra"])
                if pairs == 189:
                    solo, together, tail = clear_history.phases(start, frames)
                    locations = [clear_history.locations(o) for o in outputs]
                    self.assertEqual(locations[solo], [{}] + [{"center": 1}] * 149)
                    self.assertEqual(locations[together], [{"center": 1, "bottom": 2}] * 189
                                     + [{"bottom": 2}])
                    self.assertEqual(locations[tail], [{"bottom": 2}] * 92)
                    self.assertTrue(outputs[tail.stop].pulse)
                    self.assertFalse(any(o.pulse for o in outputs[tail.stop + 1:]))
