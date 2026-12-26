"""Check the two saved grids, their source ages and confirmed reports."""

import unittest

from lab import reference_cost as cost, reference_retry, reference_window, short_taps
from lab.baseline import starts
from lab.live_pairs import RETURN


class ReferenceCostTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gentle = list(starts("margin-lifts-a4"))[1][1]
        cls.lite = list(starts("gentle-center-a4lite"))[7][1]

    def test_source_age_across_wraps_and_expiry(self):
        shifts = (100,) + (0,) * 140
        base = (0,) * 140
        approach = (16,) + base
        for period, lag in ((3, 6), (9, 0)):
            for phase in range(period):
                history = cost.Snapshots(period, phase, lag)
                for i in range(80):
                    history((0, i) + base[2:] + (0,), shifts, base)
                    copies = list(range(phase, i - lag + 1, period))
                    self.assertEqual([row[1] for row in history.quiet], copies[-2:])
                history(approach, shifts, base)
                self.assertEqual(history.older[1], copies[-2])
                self.assertEqual(history.age, 80 - copies[-2])
                for _ in range(32 - history.age):
                    history(approach, shifts, base)
                self.assertIsNotNone(history.older)
                history(approach, shifts, base)
                self.assertIsNone(history.older)

    def test_incomplete_history_and_invalidations(self):
        base = (0,) * 140
        quiet = base + (0,)
        shifts = (100,) + base
        for event in ((180,) + base, base + (180,), (16,) + base, "shift"):
            history = cost.Snapshots(3, 0, 6)
            for _ in range(9):
                history(quiet, shifts, base)
            self.assertEqual(len(history.quiet), 1)
            if event == "shift":
                history(quiet, (99,) + base, base)
            else:
                history(event, shifts, base)
            self.assertIsNone(history.older)
            self.assertFalse(history.quiet)
            self.assertLessEqual(len(history.ring), 1)
        for args in ((3, 3, 6), (3, 0, 8), (0, 0, 0)):
            with self.assertRaises(ValueError):
                cost.Snapshots(*args)

    def test_storage_and_sampling_work(self):
        self.assertEqual(cost.cost(reference_retry.Retry(4)), (1960, 1, 1400))
        self.assertEqual(cost.cost(reference_retry.Retry(9, width=1)), (840, 1, 0))
        self.assertEqual(cost.cost(cost.Snapshots(3, 0, 6)), (560, 1 / 3, 0))

    def test_hold_and_release_at_each_phase(self):
        for frames, expected in ((self.gentle, (575, 910, 320, 0, 14, 2, 1)),
                                 (self.lite, (606, 1008, 403, 0, 0, 0, 1))):
            rows = [f.samples for f in frames]
            for label, phase, history in cost.candidates():
                if label == "median":
                    self.assertEqual(cost.replay(rows, history), reference_retry.replay(rows, 4, "Confirm"))
                else:
                    with self.subTest(label=label, phase=phase):
                        out = cost.replay(rows, history)
                        self.assertEqual(reference_window.coverage(frames, out), expected)

    def test_preceding_scan_can_confirm_a_short_burst(self):
        for delay, hits in ((-1, 0), (0, 1), (7, 1)):
            rows, start = short_taps.shifted(self.gentle, 1, delay)
            out = cost.replay(rows, cost.Snapshots(3, 2, 6))
            self.assertEqual(sum(bool(o.report[0]) for o in out[RETURN:]), hits)
            self.assertEqual([o.pulse for o in out[start:start + 3]], [bool(hits), bool(hits), False])
            del rows[start]
            empty = cost.replay(rows, cost.Snapshots(3, 2, 6))
            self.assertFalse(any(o.pulse for o in empty[RETURN:]))

    def test_sampling_period_changes_late_returns(self):
        rows, start = short_taps.shifted(self.gentle, 2, 7)
        for period, lag, hits in ((9, 0, 0), (3, 6, 2)):
            out = cost.replay(rows, cost.Snapshots(period, 2, lag))
            self.assertEqual(sum(bool(o.report[0]) for o in out[start:]), hits)
