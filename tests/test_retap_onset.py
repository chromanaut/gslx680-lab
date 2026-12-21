import unittest

from lab.baseline import starts
from lab.retap_continuation import after_lift, cases, returning
from lab.retap_onset import CHECKS, overshoot, replay, sweep
from lab.retap_timing import replay as timing, stress, weakened
from lab.short_gap import MISS, replay as control, wide_tap


class OnsetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.miss = list(starts("neighborhood-touch-a4"))[4]
        cls.split = list(starts("second-retaps-a4"))[4]
        cls.center = list(starts("centered-retaps-a4"))[7]

    def test_recorded_scans(self):
        added = {}
        for name, start, frames, _ in cases():
            base = control(start, frames)
            results = replay(start, frames, base)
            reference = timing(start, frames, base)["Sustained"]
            self.assertEqual(results["Sustained"], reference, name)
            self.assertEqual(results["Either"], reference, name)
            for rule in CHECKS:
                result = results[rule]
                self.assertEqual((result.state, result.shifts, result.home),
                                 (base.state, base.shifts, base.home))
                for f, old, new in zip(frames, base.screen, result.screen, strict=True):
                    if old != new:
                        self.assertTrue(new and f.down, (name, rule, f.scan))
                        added.setdefault(rule, set()).add((name, f.scan))
        self.assertEqual(len(added["Either"]), 16)
        self.assertEqual(added["Quarter"], added["Either"] - {(MISS, i) for i in range(140, 144)})
        self.assertEqual(added["Half"], added["Either"] - {("second-retaps-a4 6", 130)})
        self.assertIn(("centered 4", 130), added["Either"])
        self.assertEqual(sum(replay(*self.split)["Either"].screen[-16:]), 16)

    def test_weak_tap_and_overshoot(self):
        start, frames = self.miss
        span = slice(*wide_tap(frames))
        results = replay(start, weakened(start, frames))
        self.assertEqual([sum(r.screen[span]) for r in results.values()], [4, 0, 4, 4])
        for extra in (0, 31, 32):
            trial = overshoot(start, frames, extra)
            self.assertEqual(control(start, trial).peaks[-1], 96)
            expected = [96] * 4 if extra < 32 else [493, 96, 493, 493]
            self.assertEqual([r.peaks[-1] for r in replay(start, trial).values()], expected)

    def test_timing_and_stronger_neighbors(self):
        pulse, delayed, simultaneous = stress(*self.split, project=replay)
        self.assertEqual(pulse[1], [1, 0, 0, 0])
        self.assertEqual(delayed[1], [0] * 4)
        self.assertEqual(simultaneous[1], [111, 0, 0, 0])
        self.assertEqual(sweep(*self.split, -128, 96), (0, 111, 0, 0, 0))
        self.assertEqual(sweep(*self.split, -128, 128), (0, 111, 46, 46, 0))
        self.assertEqual(sweep(*self.split, -256, 96), (0, 111, 46, 46, 0))
        self.assertEqual(sweep(*self.split, -128, 160), (0, 111, 111, 111, 0))

    def test_post_lift_and_fading_rebounds(self):
        for (start, frames), simulate, expected in (
                (self.split, returning, [1, 0, 0, 0]),
                (self.center, after_lift, [0] * 4)):
            for label, trial, span in simulate(start, frames):
                reports = replay(start, trial)
                self.assertEqual([sum(r.screen[span]) for r in reports.values()], expected, label)
