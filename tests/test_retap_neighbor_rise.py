import unittest

from lab.guarded_retaps import grid_recordings
from lab.retap_home import Trial
from lab.retap_neighbor_rise import before_tap, independent_rise, qualifies, quiet_returns, replay
from lab.retap_rise_only import nearby_sweep, score
from lab.retap_rises import perturbed_trials, totals


class RetapNeighborRiseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        selected = {(90, 6), (94, 3), (96, 6)}
        cls.trials = [Trial(*args) for args in grid_recordings() if args[:2] in selected]

    def test_only_uncorrected_physical_neighbors_count(self):
        # Channel 63 is outside 62's neighborhood. The median change is 10.
        raw = {62: -20, 66: 34, 63: 110, 52: 10, 56: 10, 57: 10, 67: 10}
        previous = (-130, 0, 0, 0, 0, 0, 0)
        self.assertTrue(qualifies(24, raw, {62: 200}, previous))
        self.assertFalse(qualifies(25, raw, {62: 200}, previous))
        self.assertEqual(independent_rise(raw, {62: 200, 66: 100}, previous), 0)
        self.assertIsNone(independent_rise({62: 200, 63: 110}, {}, (0, 0)))

    def test_recovered_placements(self):
        missing = []
        for t in self.trials:
            results = nearby_sweep(t, 1, model=replay)
            missing.extend(row for row in results.values() if not row[0] and row[1])
        self.assertEqual(totals(missing), [(0, 0), (16, 72), (16, 72), (16, 72), (12, 60), (12, 60)])

    def test_quiet_scan_sweep_and_full_replay(self):
        for t, expected in zip(self.trials, [(648, 3, 0), (658, 7, 1), (641, 2, 0)], strict=True):
            quiet = dict(quiet_returns(t))
            n, low, middle = expected
            self.assertEqual(tuple(map(sum, zip(*quiet.values(), strict=True))), (0, n, low, middle, 0, 0))
            for scan, _, _, row, _ in before_tap(t):
                self.assertEqual(quiet[scan], row)

    def test_equal_rises_and_last_clear_scan(self):
        first, second, third = [list(before_tap(t)) for t in self.trials]
        self.assertEqual(first[0][1], 28)
        self.assertEqual(second[1][2], 28)
        self.assertEqual(second[1][3], (False, True, True, True, False, False))
        # At 24 counts a rejected rebound one scan before the tap hides it.
        self.assertEqual([(early[4][3], late[4][3]) for early, late in (first, second, third)],
                         [(3, 0), (5, 5), (5, 0)])

    def test_shortened_tap_and_false_presses(self):
        self.assertEqual([score(*p, model=replay) for _, p in perturbed_trials()],
                         [(0,) * 6] * 3 + [(1,) * 6] * 2)
