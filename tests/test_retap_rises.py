import unittest

from lab.guarded_retaps import controls, grid_trials, pulse_trials
from lab.retap_rises import (
    ACTIVE, CLEAR, decide, evidence, injections, measure, original, perturbations, totals,
)


class RetapRiseTests(unittest.TestCase):
    def test_first_scan_and_continuation(self):
        self.assertEqual(decide(CLEAR, 63, [100, 100, 100]), (True, False, False, False, False))
        self.assertEqual(decide(CLEAR, 64, [64, 64, 31]), (True, False, True, False, False))
        first = decide(CLEAR, 64, [64, 64, 32])
        self.assertEqual(first, (True, False, True, True, False))
        self.assertEqual(decide(first, 0, []), (True, True, True, True, False))
        self.assertEqual(decide(ACTIVE, 0, []), ACTIVE)

    def test_median_drift_and_physical_neighbors(self):
        # Channel 63 is outside the peak neighborhood. Missing cells give no support.
        raw = {62: -20, 66: 100, 63: 110, 52: 5, 56: 7, 57: 4, 67: 8}
        peak, near = evidence(raw, {62: 200}, (-130, 26, 0, -5, -3, -6, -2))
        self.assertEqual((peak, near), (100, [64, 0, 0, 0, 0]))

    def test_grid_and_marked_retaps(self):
        grid = [measure(ch, fs, tap) for _, _, ch, fs, tap in grid_trials()]
        self.assertEqual(grid[13], (5, 4, 5, 5, 5))
        self.assertEqual(totals(grid), [(12, 63), (12, 59), (12, 63), (12, 63), (12, 63)])
        pulse = totals(measure(*trial) for trial in pulse_trials())
        self.assertEqual(pulse, [(12, 44), (12, 37), (12, 44), (12, 44), (12, 44)])

    def test_earlier_controls_and_original_starts(self):
        self.assertEqual([measure(*trial) for trial in controls()], [
            (4, 4, 4, 4, 4), (3, 2, 3, 3, 3), (5, 4, 5, 5, 0), (4, 4, 4, 4, 4)] + [(0,) * 5] * 4)
        self.assertEqual(list(original()), [("short-retaps-a4 10", 818, (True, False, True, True, True))])

    def test_paired_overshoot_and_shortened_tap(self):
        self.assertEqual([row for _, row in perturbations()], [
            (1, 0, 0, 0, 0), (2, 1, 0, 0, 0), (1, 0, 1, 0, 0),
            (1, 0, 1, 1, 1), (1, 0, 1, 1, 1)])

    def test_injected_onsets_and_extensions(self):
        returns = list(injections())
        self.assertEqual(len(returns), 14128)
        for tail, expected in (
                (False, [(4075, 0, 0, 0, 0), (6435, 0, 1, 0, 0), (3585, 0, 3585, 4, 0)]),
                (True, [(9, 9, 9, 9, 6), (15, 15, 15, 15, 12), (9, 9, 9, 9, 8)])):
            for size, counts in enumerate(expected, 1):
                rows = [row for _, _, n, active, row in returns if n == size and active == tail]
                self.assertEqual(tuple(map(sum, zip(*rows, strict=True))), counts)
        early = [(trial, scan) for trial, scan, _, tail, row in returns if not tail and row[3]]
        self.assertEqual(early, [(1, 526)] * 4)
