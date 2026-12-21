import unittest

from lab.baseline import starts
from lab.centered_retaps import interval, shorten
from lab.four_scan import RULES, proposal, replace_tap, replay
from lab.lift_rebound import rebound
from lab.retap_confirm import inject
from lab.retap_continuation import after_lift, cases
from lab.retap_delay import disturbance, overshoots
from lab.short_gap import MISS, wide_tap


class FourScanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        centered = list(starts("centered-retaps-a4"))[1::2]
        cls.center = centered[3]
        cls.fast = centered[7]

    def test_decision_and_return(self):
        start, frames = self.fast
        gap, begin, end = interval(frames)
        self.assertEqual(gap, 4)
        i, shifts = proposal(start, frames[:begin])
        self.assertEqual((i, frames[i].scan), (begin - 1, 128))
        self.assertIsNone(proposal(start, frames[:i]))
        self.assertEqual({c: v for c, v in zip(start.channels, shifts) if v}, {52: 435, 57: 427})
        results = replay(start, frames)
        self.assertEqual(results["Five"].state, 137)
        for rule in ("Five", "Both", "Strong"):
            self.assertEqual(results[rule].peaks[begin:end], (164, 177, 158, 109))
        for rule in ("Four", "One", "Two"):
            self.assertEqual(results[rule].peaks[begin:end], (457, 456, 447, 423))
        prefix = replay(start, frames[:begin + 1])
        for rule in RULES:
            self.assertEqual(prefix[rule].peaks, results[rule].peaks[:begin + 1])

    def test_marginal_onset_cannot_start_late(self):
        start, frames = self.fast
        _, begin, end = interval(frames)
        for delta, expected in ((4, 4), (5, 0)):
            trial = frames.copy()
            trial[begin] = inject(start, frames[begin], {52: -42 + delta})
            self.assertEqual(sum(replay(start, trial)["Two"].screen[begin:end]), expected)

    def test_recorded_controls(self):
        added = {rule: set() for rule in RULES}
        lost = []
        for name, start, frames, _ in cases():
            results = replay(start, frames)
            base = results["Five"]
            for f, old, new in zip(frames, base.screen, results["Four"].screen, strict=True):
                if old and not new:
                    lost.append((name, f.scan))
            for rule in RULES:
                result = results[rule]
                self.assertEqual((result.state, result.shifts, result.home),
                                 (base.state, base.shifts, base.home))
                for f, old, new in zip(frames, base.peaks, result.peaks, strict=True):
                    if old != new:
                        self.assertLess(old, 180)
                        self.assertTrue(new >= 180 and f.down)
                        added[rule].add((name, f.scan))
        self.assertEqual(lost, [("second-retaps-a4 7", 797)])
        fourth = {("centered 4", i) for i in range(130, 133)}
        eighth = {("centered 8", i) for i in range(129, 133)}
        self.assertEqual(added["Strong"], fourth)
        self.assertEqual(added["One"], fourth | eighth)
        self.assertEqual(added["Two"], fourth | eighth)
        self.assertEqual(added["Both"], {("centered 4", 130)} | {(MISS, i) for i in range(140, 144)})

    def test_shortened_gaps(self):
        follow = list(starts("follow-touch-a4"))[1::2]
        for index, count in ((2, 0), (3, 0), (5, 1)):
            start, frames = follow[index]
            _, end = wide_tap(frames)
            trial, begin, end = shorten(frames[:end + 24], 4)
            active = replay(start, trial)["Two"].screen
            self.assertEqual(sum(active[begin:end]), count)
            self.assertFalse(any(active[:begin] + active[end:]))

    def test_old_counterexamples(self):
        start, frames = self.center
        for label, trial, span in after_lift(start, frames):
            results = replay(start, trial)
            self.assertFalse(any(results["Two"].screen[span]), label)
            self.assertEqual(sum(results["One"].screen[span]), 24 if "positive" in label else 0)
        start, frames = list(starts("neighborhood-touch-a4"))[4]
        for label, trial, span in overshoots(start, frames):
            self.assertFalse(any(replay(start, trial)["Two"].screen[span]), label)
        start, frames = list(starts("second-retaps-a4"))[4]
        _, quiet = rebound(frames)
        for peak, extra in ((-128, 160), (-256, 208)):
            results = replay(start, disturbance(start, frames, quiet, peak, extra))
            self.assertEqual(sum(results["Four"].screen[quiet]), 111)
            self.assertFalse(any(results["Two"].screen[quiet]))

    def test_disturbance_immediately_after_decision(self):
        start, frames = self.fast
        for length in (1, 4):
            for extra in (142, 143):
                trial, span = replace_tap(start, frames, -128, extra, length)
                results = replay(start, trial)
                self.assertFalse(any(results["Five"].screen[span]))
                self.assertEqual(sum(results["Two"].screen[span]), length if extra == 143 else 0)
                self.assertFalse(results["Two"].screen[-1])
            trial, span = replace_tap(start, frames, -256, 208, length)
            self.assertEqual(sum(replay(start, trial)["Strong"].screen[span]), length)
