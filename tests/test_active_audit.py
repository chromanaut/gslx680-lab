"""Matched contact, pulse and position checks for experiment 153."""

import unittest

from lab.active_audit import Timing, audit, compare
from lab.baseline import starts
from lab.slow_lifts import Output


LEFT, RIGHT = (128, 320), (384, 320)
A, B = (1, LEFT), (2, RIGHT)
HOLD = [[LEFT], []]
TAIL = [[], []]


def outputs(*points):
    """Unreported startup finger, return, release pulse and silence."""
    rows = [(), (), *points, (), ()]
    return [Output((list(row), False, False), bool(row or rows[i - 1]), False)
            for i, row in enumerate(rows)]


class ActiveAuditTests(unittest.TestCase):
    def test_pair_reorders_and_continuity(self):
        ref = HOLD + [[LEFT], [RIGHT, LEFT], [LEFT, RIGHT], [RIGHT]] + TAIL
        old = outputs((A,), (A,), (A, B), (B,))
        new = outputs((A,), (A, B), (A, B), (B,))
        counts, common, added, changed = audit(ref, old, new)
        self.assertEqual((counts["pairs"], counts["Current", "pairs"], counts[18, "pairs"]), (2, 1, 2))
        self.assertEqual(counts["Current", "first pair scan missed"], 1)
        self.assertEqual((counts[18, "switch"], counts["id"], counts["lost"]), (0, 0, 0))
        self.assertEqual(common, [(0, 0, 0)] * 5)
        self.assertEqual((added, changed), ([0], []))

    def test_switch_and_loss_are_distinct_from_motion(self):
        ref = HOLD + [[LEFT, RIGHT]] * 3 + TAIL
        old = outputs((A, B), (A, B), (A, B))
        new = outputs((A, B), ((1, RIGHT), (2, LEFT)), ((2, (131, 324)),))
        counts, common, added, _ = audit(ref, old, new)
        self.assertEqual(counts[18, "switch"], 2)
        self.assertEqual(counts["id"], 3)
        self.assertEqual(counts["lost"], 1)
        self.assertEqual(counts[18, "last pair scan missed"], 1)
        self.assertEqual((added, common[-1]), ([], (0, 5, 5)))

    def test_extra_point_late_lift_and_bad_pulse_are_rejected(self):
        ref = HOLD + [[LEFT], []] + TAIL
        old = outputs((A,), ())
        for invalid in (outputs((A, B), ()), outputs((A,), (A,))):
            with self.assertRaisesRegex(ValueError, "extra finger"):
                audit(ref, old, invalid)
        invalid = old.copy()
        invalid[3] = invalid[3]._replace(pulse=False)
        with self.assertRaisesRegex(ValueError, "pulse"):
            audit(ref, old, invalid)

    def test_home_cancel_and_changed_startup_are_rejected(self):
        ref = HOLD + [[LEFT]] + TAIL
        old = outputs((A,))
        for home, cancel in ((False, True), (True, False)):
            invalid = old.copy()
            invalid[2] = Output(([], home, cancel), True, False)
            with self.assertRaisesRegex(ValueError, "Home, cancellation"):
                audit(ref, old, invalid)
        invalid = old.copy()
        invalid[0] = old[2]
        with self.assertRaisesRegex(ValueError, "startup"):
            audit(ref, old, invalid)

    def test_marked_a4_recovers_one_retap(self):
        start, frames = list(starts("grid-onsets-a4"))[5]
        counts, _, gained, changes = compare(start, frames)
        self.assertEqual((counts["added"], counts["lost"]), (3, 0))
        self.assertLess(max(gained), 15)
        self.assertEqual(changes, [(602 - 17, 3, Timing(0, 0, None, None), Timing(3, 1, 0, 0))])

    def test_lite_gentle_hold_no_longer_splits(self):
        start, frames = list(starts("gentle-center-a4lite"))[1]
        counts, _, _, changes = compare(start, frames)
        self.assertEqual((counts["added"], counts["lost"]), (76, 0))
        self.assertEqual((counts["Current", "early"], counts[18, "early"]), (9, 0))
        self.assertEqual(changes, [(571 - 17, 412, Timing(335, 9, 3, 10), Timing(411, 1, 1, 0))])
