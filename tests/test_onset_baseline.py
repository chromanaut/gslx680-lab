"""Acquisition, continuity and release controls for experiment 151."""

import unittest

from lab import margin_sweep, onset_baseline as onset
from lab.baseline import starts
from lab.recorded_noise import PREFIX
from lab.slow_lifts import Output


CLEAR = [(0,) * 141] * 21


def report(*points):
    return Output((list(enumerate(points, 1)), False, False), bool(points), False)


class OnsetBaselineTests(unittest.TestCase):
    def test_continuity_expires_and_cannot_be_shared(self):
        gate = onset.Gate("Onset")
        gate.advance(report((100, 100)))
        self.assertFalse(gate.claim((133, 100)))
        self.assertTrue(gate.claim((132, 100)))
        self.assertFalse(gate.claim((100, 100)))
        gate.advance(report((100, 100), (200, 100)))
        self.assertFalse(gate.claim((150, 100)))
        self.assertTrue(gate.claim((264, 100)))
        gate.advance(report())
        self.assertFalse(gate.claim((100, 100)))

    def test_grace_is_per_contact_and_requires_a_rise(self):
        gate = onset.Gate("Grace")
        left, right = (80, 320), (480, 320)

        def check(point, value, rise=24):
            return gate.accept(point, [value] + [0] * 139, [0] * 140, {0: rise}, (0,))

        gate.advance(report(left, right))
        self.assertTrue(check(left, 0))
        self.assertTrue(check(right, 24))
        gate.advance(report(left, right))
        self.assertFalse(check(left, 0))
        self.assertTrue(check(right, 0))
        gate.advance(report(right))
        self.assertTrue(check(right, 24))
        gate.advance(report(right))
        self.assertFalse(check(right, 0, 23))

    def test_no_burst_and_unconfirmed_join_stay_quiet(self):
        self.assertEqual(onset.burst(CLEAR, 0, neighbor=0)[1:], CLEAR[1:])
        for bottom, duration in ((False, 0), (True, 0), (True, 1)):
            rows = onset.burst(CLEAR, duration, bottom)
            for rule in ("Median24", "Onset", "Grace"):
                self.assertFalse(any(onset.activity(rows, rule, bottom)))

    def test_single_and_paired_false_holds_after_burst(self):
        for bottom, duration in ((False, 1), (True, 2)):
            rows = onset.burst(CLEAR, duration, bottom)
            for rule, tail in (("Median24", 0), ("Onset", 12 - duration), ("Grace", 1)):
                hits = onset.activity(rows, rule, bottom)
                self.assertEqual(hits[:duration], [False] * (duration - 1) + [True])
                self.assertEqual(hits[duration:], [True] * tail + [False] * (12 - duration - tail))

    def test_lite_round_two_continuation(self):
        _, frames = list(starts("grid-onsets-a4lite"))[3]
        rows = [f.samples for f in frames]
        for rule, pattern in ((18, "111111"), ("Median24", "010000"),
                              ("Onset", "011111"), ("Grace", "011111")):
            outputs = onset.replay(rows, rule)[2]
            self.assertEqual("".join("1" if out.report[0] else "0"
                                     for f, out in zip(frames, outputs, strict=True)
                                     if 610 <= f.scan <= 615), pattern)

    def test_lite_transfer_loses_confirmation_at_start(self):
        case = next(c for c in margin_sweep.targets() if c.device == "a4lite")
        indices = [i for i, down in enumerate(case.expected, PREFIX) if down]
        self.assertEqual(list(onset.joins([case])),
                         [(*case[:3], indices[1], False, True, True)])
        for rule in (18, "Raw24", "Median24", "Onset", "Grace"):
            _, scans, outputs = onset.replay(case.rows, rule)
            self.assertEqual(scans[indices[0]][2] is not None, rule == 18)
            self.assertIsNotNone(scans[indices[1]][2])
            self.assertEqual([len(outputs[i].report[0]) for i in indices],
                             [1, 2 if rule == 18 else 1, 2, 2, 2, 2])
