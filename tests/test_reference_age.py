"""Verify bounded clear references on the marked A4 and Lite recordings."""

import unittest

from lab import reference_age as age
from lab.baseline import starts
from lab.live_pairs import RETURN
from lab.margin_live import replay as original
from lab.secondary_probe import snapshot


class ReferenceAgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rounds = list(starts("margin-lifts-a4"))[1::2]
        cls.start, cls.frames = cls.rounds[0]
        cls.rows = [f.samples for f in cls.frames]

    def test_live_and_wait_controls(self):
        live = age.replay(self.rows)
        self.assertEqual([snapshot(f.scan, o) for f, o in zip(self.frames, live, strict=True)],
                         [f.snapshot for f in self.frames])
        self.assertEqual(age.replay(self.rows, 0), original(self.rows, 18, "Wait"))
        self.assertFalse(any(out.pulse for out in live[RETURN:]))

    def test_minimum_age_and_independent_neighbor(self):
        self.assertIsNone(age.shortest(self.frames, 17))
        self.assertEqual(age.shortest(self.frames), (18, 558, 576, (201, 73, 33, 73)))
        self.assertEqual(age.support(self.rows[579 - 17], self.start.rule.shift, self.rows[558 - 17]),
                         (232, 93, 30, 93))
        for depth, limit, first in ((3, 18, 576), (10, 23, 574), (11, 21, 571)):
            before = age.replay(self.rows, depth, limit - 1)
            self.assertFalse(any(o.pulse for o in before[RETURN:]))
            at = age.replay(self.rows, depth, limit)
            self.assertEqual(next(f.scan for f, o in zip(self.frames[RETURN:], at[RETURN:], strict=True)
                                  if o.report[0]), first)

    def test_one_scan_changes_the_outcome(self):
        results = {depth: (span, hits, extra) for depth, span, hits, extra in age.sweep(self.frames)}
        self.assertEqual(results[3], ((576, 578), 3, 0))
        self.assertEqual(results[9], ((575, 628), 54, 0))
        self.assertEqual(results[10], ((574, 910), 320, 17))
        self.assertEqual(results[11], ((571, 571), 0, 1))
        outputs = age.replay(self.rows, 10)
        self.assertTrue(all(o.report[0] for o in outputs[574 - 17:911 - 17]))
        self.assertEqual([o.pulse for o in outputs[910 - 17:913 - 17]], [True, True, False])
        outputs[911 - 17] = outputs[911 - 17]._replace(pulse=False)
        with self.assertRaisesRegex(ValueError, "pulse"):
            age.audit(self.frames, outputs)

    def test_forget_old_sample_on_contact_shift_change_or_new_quiet_run(self):
        with self.assertRaises(ValueError):
            age.Earlier(4, 3)
        base = self.rows[558 - 17]
        shifts = self.start.rule.shift
        for event in (0, 140, "shift", "quiet"):
            history = age.Earlier(1, 32)
            history(base, shifts, base)
            history(self.rows[561 - 17], shifts, base)
            self.assertEqual(history.older, base[:140])
            changed = list(self.rows[562 - 17])
            altered = shifts.copy()
            if event == "shift":
                altered[67] += 1
            elif event == "quiet":
                changed = base
            else:
                changed[event] = 180
            history(changed, altered, base)
            self.assertIsNone(history.older)

    def test_normal_release_and_no_return(self):
        for _, frames in self.rounds[1:]:
            rows = [f.samples for f in frames]
            wait = age.replay(rows, 0)
            for depth in (3, 10, 11):
                self.assertEqual(age.replay(rows, depth), wait)
            self.assertFalse(wait[-1].pulse)

    def test_lite_return_and_false_holds(self):
        _, frames = list(starts("gentle-center-a4lite"))[7]
        rows = [f.samples for f in frames]
        for depth, hits in ((0, 398), (3, 400), (10, 404), (11, 404)):
            outputs = age.replay(rows, depth)
            self.assertEqual(sum(bool(o.report[0]) for o in outputs[RETURN:]), hits)
            self.assertEqual(age.audit(frames, outputs)["clear"], 0)
            self.assertEqual(tuple(age.false_holds(depth)), (12, 12))
