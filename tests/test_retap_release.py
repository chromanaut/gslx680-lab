import unittest

from lab.guarded_retaps import controls, grid_trials, pulse_trials
from lab.retap_release import injections, margin, measure, original, replay
from lab.retap_rises import perturbed_trials, totals


class RetapReleaseTests(unittest.TestCase):
    def test_full_grid_and_pulse_retaps(self):
        grid = [measure(ch, fs, tap) for _, _, ch, fs, tap in grid_trials()]
        self.assertEqual(totals(grid), [(12, 63)] * 4)
        marked = [measure(*trial) for trial in pulse_trials()]
        self.assertEqual(totals(marked), [(12, 44)] * 3 + [(12, 41)])
        self.assertEqual([i for i, row in enumerate(marked, 1) if row[0] != row[3]], [2, 3, 9])

    def test_strong_drops_the_last_scan(self):
        for i, (channels, frames, tap) in enumerate(pulse_trials(), 1):
            if i in (2, 3, 9):
                rows = replay(channels, frames)
                self.assertEqual(rows[tap[1] - 1], (True, True, True, False))
                self.assertEqual(rows[tap[1]], (False,) * 4)

    def test_original_starts_bottom_taps_and_lift_controls(self):
        self.assertEqual(list(original()), [])
        self.assertEqual([measure(*trial) for trial in controls()],
                         [(n,) * 4 for n in (4, 3, 5, 4, 0, 0, 0, 0)])

    def test_single_scan_tap_and_simulated_onsets(self):
        self.assertEqual([measure(*trial) for _, trial in perturbed_trials()],
                         [(0,) * 4] * 3 + [(1,) * 4] * 2)

    def test_extensions_and_early_triggers(self):
        results = list(injections())
        early = [(trial, scan, size, span, counts)
                 for trial, scan, tail, size, span, counts in results if not tail]
        self.assertEqual(early, [(1, 526, 3, 1, (1,) * 4)] * 4)
        for length in (1, 3):
            for size, cases in enumerate((9, 15, 9, 2), 1):
                rows = [row for _, _, tail, n, span, row in results if tail and n == size and span == length]
                expected = (length, length if size >= 3 else 0, length if size == 4 else 0,
                            length if size == 4 else 0)
                self.assertEqual(rows, [expected] * cases)

    def test_fourth_reading_margin(self):
        self.assertEqual(list(margin()), [
            (0, (True, True, False, False)),
            (6, (True, True, False, False)),
            (7, (True, True, True, False))])
