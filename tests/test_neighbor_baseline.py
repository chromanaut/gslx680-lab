"""Regression checks for the startup baseline comparison in experiment 150."""

import unittest

from lab import margin_sweep, neighbor_baseline as baseline, recorded_noise


class NeighborBaselineTests(unittest.TestCase):
    def test_same_unshifted_cell_must_pass_both_checks(self):
        raw = [0] * 141
        delta = [0] * 140
        shifts = [0] * 140
        raw[72], raw[77] = 23, 24
        delta[72], delta[77] = 24, 23

        def passes():
            return baseline.witness("Raw24", raw, shifts, delta, (72, 77))

        self.assertFalse(passes())
        delta[77] = 24
        self.assertTrue(passes())
        shifts[77] = 1
        self.assertFalse(passes())

    def test_median_excludes_home_and_uses_both_middle_cells(self):
        raw = [0] * 70 + [2] * 70 + [300]
        for value in (24, 25):
            raw[72] = value
            self.assertEqual(baseline.witness("Median24", raw, {72: 0}, {72: 24}, (72,)),
                             value == 25)

    def test_flat_return_rejected_even_with_two_strong_drops(self):
        for neighbor in (116, 180):
            for rule in baseline.RULES:
                hits = margin_sweep.negative(rule, 244, neighbor, run=baseline.replay)
                self.assertEqual(hits, 12 if rule == 18 or (rule == "Current" and neighbor == 180) else 0)

    def test_common_and_local_offsets(self):
        clear = [(0,) * 141] * 21
        common = baseline.inject(clear, 144, offset=range(140))
        local = baseline.inject(clear, 144, offset=(72, 77))
        self.assertEqual(baseline.false_scans(common, "Raw24"), 12)
        self.assertEqual(baseline.false_scans(common, "Median24"), 0)
        self.assertEqual(baseline.false_scans(local, "Median24"), 12)

    def test_measured_idle_is_preserved(self):
        for device in ("a4", "a4lite"):
            rows = next(baseline.windows(device))
            control = baseline.inject(rows, 0)
            drop = baseline.inject(rows, 220)
            self.assertEqual(drop[9:], rows[9:])
            self.assertEqual(control[1:], rows[1:])
            self.assertEqual(drop[8][62], rows[8][62] - 280)
            self.assertEqual(baseline.false_scans(control, 18), 0)
            self.assertEqual(baseline.false_scans(drop, "Median24"), 0)
            self.assertGreater(baseline.false_scans(drop, 18), 0)

    def test_weak_retap_join_and_lite_continuation(self):
        results = {}
        for case in margin_sweep.targets():
            results[case[:4]] = tuple(recorded_noise.score(case, outputs)["detected"]
                                      for outputs in baseline.columns(case.rows).values())
        self.assertEqual(results, {
            ("a4", 3, "return/3", False): (0, 3, 3, 3, 3),
            ("a4", 7, "return/3", True): (0, 1, 1, 1, 1),
            ("a4lite", 3, "return/5", True): (5, 5, 5, 4, 4),
        })
