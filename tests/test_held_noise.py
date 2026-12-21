import unittest

from lab.held_noise import adjust, idle, onsets, trials
from lab.recovery import CLOSED


class HeldNoiseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = {(exp, n): (tap, runs) for exp, n, tap, runs in trials()}

    def test_scale_before_rounding_and_leave_home_alone(self):
        # A median of 2.5 gives 1 after quarter scaling, but 0 if rounded twice.
        row = [2] * 70 + [3] * 70 + [180]
        self.assertEqual(adjust(row, "quarter"), [1] * 70 + [2] * 70 + [180])
        with self.assertRaises(ValueError):
            adjust(row[:-1], "full")

    def test_hold_and_recovery(self):
        self.assertEqual(len(self.rows), 12)
        self.assertEqual(sum(run["raw"].hold_runs for _, run in self.rows.values()), 8)
        self.assertEqual(sum(run["quarter"].hold_runs for _, run in self.rows.values()), 2)
        _, first = self.rows[90, 1]
        self.assertEqual(first["raw"].hold, (259,))
        self.assertEqual(first["reports"].hold, ())
        self.assertEqual(first["reports"].decision, CLOSED)
        self.assertEqual(first["full"].decision, 410)
        _, long_hold = self.rows[94, 1]
        self.assertEqual([len(long_hold[m].hold) for m in ("raw", "quarter", "full")], [310, 309, 307])
        tap, last = self.rows[94, 6]
        self.assertEqual(last["raw"].hold, (207, 211, 213, 215, 217))
        self.assertEqual(last["quarter"].hold, ())
        self.assertEqual(tap, tuple(range(600, 612)))
        for mode, run in last.items():
            expected = tap[:-1] if mode in ("raw", "reports") else tap
            self.assertEqual(run.retap, expected)

    def test_gesture_costs(self):
        for key, (tap, runs) in self.rows.items():
            raw = runs["raw"]
            for mode, r in runs.items():
                with self.subTest(round=key, mode=mode):
                    placement = raw.placement
                    bottom = raw.bottom
                    if key == (94, 5):
                        self.assertEqual(placement[0], 165)
                        self.assertEqual(bottom[-1], 189)
                        if mode in ("half", "full", "reports"):
                            placement = placement[1:]
                        if mode in ("full", "reports"):
                            bottom = bottom[:-1]
                    self.assertEqual((r.placement, r.bottom), (placement, bottom))
                    self.assertFalse(r.outside or r.home)
                    if key != (94, 6):
                        self.assertEqual(r.retap, tap)
            self.assertEqual(runs["reports"].decision, raw.decision)

    def test_idle_and_earlier_light_contacts(self):
        self.assertEqual(list(idle()), [32, 1025] * 6)
        changes = {(name, scan): peaks for name, scan, peaks in onsets()}
        self.assertEqual(set(changes), {("two-finger-touch", 602), ("controller", 2744)})
        self.assertEqual(changes["two-finger-touch", 602]["quarter"], 176)
        self.assertEqual(changes["controller", 2744]["quarter"], 180)
