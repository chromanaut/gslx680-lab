"""Timing and fallback checks for experiment 149."""

import unittest

from lab import deferred_margin as delay, margin_sweep
from lab.distant_probe import grid


HOME = grid(contact=(140,))
DROP = grid(62, 67)


class DeferredMarginTests(unittest.TestCase):
    def test_stable_drop_promotes_on_following_scan_only(self):
        for rule, length in (("Wait8", 8), ("Wait16", 16)):
            model, _, _ = delay.replay([HOME] + [DROP] * (length + 1), rule)
            self.assertEqual(model.promoted, 18 + length)
            self.assertEqual([s[62] for s in model.shifts],
                             [0] * 6 + [320] * (length - 5) + [366])

    def test_negative_step_boundary_and_existing_false_contact(self):
        for rule, length in (("Wait8", 8), ("Wait16", 16)):
            for neighbor in (116, 180):
                for duration in (5, length - 1, length, length + 1, 32):
                    hits = margin_sweep.negative(rule, 198, neighbor, length=duration, run=delay.replay)
                    self.assertEqual(hits, 12 if duration >= length else 0)
                self.assertEqual(margin_sweep.negative(rule, 197, neighbor, length=length,
                                                      run=delay.replay), 0)
            self.assertEqual(margin_sweep.negative(rule, 244, 180, run=delay.replay), 12)

    def test_changed_drop_and_new_activity_cancel_the_upgrade(self):
        for interruption in (grid(), HOME, grid(62, 67, contact=(0,))):
            rows = [HOME] + [DROP] * 6 + [interruption] + [DROP] * 16
            model, _, outputs = delay.replay(rows, "Wait8")
            self.assertIsNone(model.promoted)
            self.assertEqual(outputs, delay.replay(rows, "Current")[2])
            self.assertEqual(model.shift[62], 320)

    def test_uninterrupted_start_and_deadline(self):
        model, _, _ = delay.replay([DROP] * 20, "Wait8")
        self.assertIsNone(model.promoted)
        self.assertEqual(model.shift[62], 320)
        model = delay.Deferred(3)
        model.report(model.last_scan - 7, HOME)
        for i in range(model.last_scan - 6, model.last_scan + 3):
            model.report(i, DROP)
        self.assertIsNone(model.promoted)
        self.assertEqual(model.shift[62], 320)

    def test_original_boundary_gestures(self):
        for case in margin_sweep.targets():
            runs = delay.columns(case.rows)
            for rule in delay.DELAYS:
                self.assertEqual(runs[rule][delay.recorded_noise.PREFIX:],
                                 runs[18][delay.recorded_noise.PREFIX:])

    def test_shortened_marked_retap(self):
        selected = []
        for trial in delay.quick_inputs():
            exp, n, gap = trial[0]
            if (exp, n) == (116, 3):
                selected.append(trial)
                if gap == 10:
                    break
        scores = delay.quick(selected)
        for gap in range(0, 11, 2):
            for rule, minimum in (("Current", 16), (18, 0), ("Wait8", 2), ("Wait16", 10)):
                counts = scores[gap, rule]
                self.assertEqual(counts["scans"], 3 if gap >= minimum else 0)
                self.assertFalse(counts["early"] or counts["late"] or counts["split"])
