"""Experiment 179. Check abrupt crossings, available grids and a false confirmation."""

import unittest

from lab import abrupt_retry as abrupt, reference_age, reference_retry
from lab.confirmed_retry import Confirmed
from lab.snapshot_support import Decision


class AbruptRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = dict(abrupt.cases())

    def test_snapshot_age_and_reset(self):
        shifts = [0] * 141
        shifts[62] = 200
        quiet = [0] * 141
        quiet[62] = -200
        jump = (0,) * 141
        for count, source, age in ((9, None, None), (10, 0, 10), (11, 0, 11), (12, 0, 12), (13, 3, 10)):
            history = abrupt.Abrupt()
            for i in range(count):
                quiet[0] = i
                history.collect(tuple(quiet), shifts)
            if count == 9:
                self.assertIsNone(history.collect(jump, shifts))
                self.assertIsNone(history.older)
                continue
            self.assertEqual(history.collect(jump, shifts), 62)
            self.assertEqual((history.older[0], history.age), (source, age))
            for _ in range(32 - history.age):
                self.assertEqual(history.collect(jump, shifts), 62)
            self.assertEqual(history.age, 32)
            self.assertIsNone(history.collect(jump, shifts))
            self.assertIsNone(history.older)

    def test_hold_needs_repeated_checks_of_the_same_source(self):
        frames = self.frames["retry-holds/1"]
        rows = [f.samples for f in frames]
        trace = list(abrupt.decisions(rows))
        self.assertEqual(trace[0], (559, Decision.REJECT, 549, (271.5, 32.5, 21.5, 21.5), (343, 49, 34, 34)))
        self.assertEqual([d[:3] for d in trace[-2:]], [(571, Decision.OLDER, 549), (572, Decision.CURRENT, 549)])
        sources = abrupt.alternatives(rows, 559)
        self.assertEqual((len(sources), max(sources), min(sources)), (11, 541, 527))
        out = abrupt.replay(rows, abrupt.candidate())
        self.assertEqual(reference_retry.spans(frames, out), [(572, 915)])
        self.assertFalse(out[571 - 17].pulse)
        self.assertEqual([o.pulse for o in out[916 - 17:918 - 17]], [True, False])
        reference_age.audit(frames, out)

    def test_tap_and_missed_center_before_second_finger(self):
        for name, start, end in (("retry-lifts/2", 553, 558), ("slow-pairs/2", 601, 1031)):
            frames = self.frames[name]
            out = abrupt.replay([f.samples for f in frames], abrupt.candidate())
            self.assertEqual(reference_retry.spans(frames, out), [(start, end)])
            self.assertFalse(any(len(o.report[0]) == 2 for o in out))
            if name == "slow-pairs/2":
                # The same ID jumps between fingers without a release.
                self.assertEqual([out[s - 17].report[0] for s in (749, 750)],
                                 [[(1, (336, 474))], [(1, (246, 792))]])
            reference_age.audit(frames, out)

    def test_controls_match_through_release(self):
        for name in ("retry-holds/2", "retry-holds/3", "retry-holds/4", "retry-lifts/1"):
            rows = [f.samples for f in self.frames[name]]
            self.assertEqual(abrupt.replay(rows, Confirmed()), abrupt.replay(rows, abrupt.candidate()))

    def test_longer_drop_allows_a_false_confirmation(self):
        window = next(w for d, n, i, w in abrupt.windows(12) if (d, n, i) == ("a4", 1, 42))

        def rebound(data):
            return next(rows for label, depth, rows in abrupt.disturbances(data)
                        if (label, depth) == ("hold", 320))

        short, long = rebound(window[-21:]), rebound(window)
        self.assertEqual(long[13:], short[1:])
        self.assertEqual(abrupt.presses(abrupt.replay(long, Confirmed())), set())
        out = abrupt.replay(long, abrupt.candidate())
        self.assertEqual(abrupt.presses(out), {4})
        self.assertEqual([o.pulse for o in out[41 - 17:45 - 17]], [False, True, True, False])
