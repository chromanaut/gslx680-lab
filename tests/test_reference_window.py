"""Check the sensitivity of quiet references to placement and neighbor support."""

import unittest

from lab import reference_age, reference_window as window
from lab.baseline import starts
from lab.live_pairs import RETURN


class ReferenceWindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gentle, cls.normal, cls.clear = [f for _, f in list(starts("margin-lifts-a4"))[1::2]]
        cls.lite = list(starts("gentle-center-a4lite"))[7][1]

    def score(self, frames, skip, method="median"):
        outputs = window.replay([f.samples for f in frames], method, 10, skip)
        return window.coverage(frames, outputs)

    def test_skip_and_signed_rounding(self):
        for method, expected in (("mean", (-2, 25)), ("median", (-2, 1))):
            history = window.Window(method, 4, 1)
            history.quiet.extend([(-3, 0), (-2, 1), (-1, 2), (0, 100), (99, 99)])
            self.assertEqual(history.reference(), expected)
        for args in (("peak", 1, 0), ("mean", 0, 0), ("median", 1, -1), ("mean", 10, 23)):
            with self.assertRaises(ValueError):
                window.Window(*args)

    def test_single_reading_matches_previous_replay(self):
        rows = [f.samples for f in self.gentle]
        single = window.replay(rows, "mean", 1, 9)
        self.assertEqual(single, reference_age.replay(rows, 10))
        self.assertEqual(window.coverage(self.gentle, single), (574, 910, 320, 1, 14, 2, 1))

    def test_median_plateau_and_its_limits(self):
        for skip in (3, 4, 5):
            self.assertEqual(self.score(self.gentle, skip), (575, 910, 320, 0, 14, 2, 1))
        short = self.score(self.gentle, 2)
        self.assertEqual(short, (575, 890, 309, 0, 7, 0, 1))
        self.assertEqual(self.score(self.gentle, 4, "mean"), short)
        self.assertEqual(list(window.first_run(self.gentle, 2)),
                         [(575, 213, (207, 73, 41, 73)), (891, 214, (212, 106, 31, 119))])
        self.assertEqual(self.score(self.gentle, 6), (571, 571, 0, 1, 0, 0, 1))

    def test_lite_loses_support_immediately(self):
        self.assertEqual(sum(f.down for f in self.lite[RETURN:]), 406)
        self.assertEqual(self.score(self.lite, 2), (605, 605, 1, 0, 0, 0, 1))
        self.assertEqual(list(window.first_run(self.lite, 2)),
                         [(605, 210, (221, 77, 34, 32)), (606, 220, (233, 71, 30, 30))])
        self.assertEqual(self.score(self.lite, 3), (605, 1008, 404, 0, 0, 0, 1))

    def test_normal_lift_clear_return_and_known_false_holds(self):
        self.assertEqual(self.score(self.normal, 4), (551, 899, 349, 0, 0, 0, 1))
        self.assertEqual(self.score(self.clear, 4), (None, None, 0, 0, 0, 0, 0))
        self.assertEqual(tuple(window.false_holds("median", 10, 4)), (12, 12))
