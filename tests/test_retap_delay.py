import unittest

from lab.baseline import starts
from lab.lift_rebound import rebound
from lab.retap_continuation import after_lift, cases
from lab.retap_delay import disturbance, overshoots, reduce_second, replay, sweep
from lab.retap_onset import replay as immediate
from lab.retap_timing import weakened
from lab.short_gap import MISS, replay as control, wide_tap


class DelayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.miss = list(starts("neighborhood-touch-a4"))[4]
        cls.split = list(starts("second-retaps-a4"))[4]
        cls.center = list(starts("centered-retaps-a4"))[7]

    def test_recorded_changes(self):
        removed = {rule: set() for rule in ("Wait", "Selective", "Growth")}
        for name, start, frames, tap in cases():
            ordinary = control(start, frames)
            reports = replay(start, frames, ordinary)
            baseline = immediate(start, frames, ordinary)["Either"]
            self.assertEqual(reports["Either"], baseline, name)
            for rule in removed:
                result = reports[rule]
                self.assertEqual((result.state, result.shifts, result.home),
                                 (ordinary.state, ordinary.shifts, ordinary.home))
                for f, base, old, new in zip(frames, ordinary.screen, baseline.screen,
                                             result.screen, strict=True):
                    if old != new:
                        self.assertTrue(old and not base, (name, f.scan))
                        removed[rule].add((name, f.scan))
                if tap:
                    begin, end = tap
                    self.assertFalse(any(result.screen[end:end + 24]))
                    if baseline.screen[begin] and not result.screen[begin]:
                        missed = rule == "Wait" and name == "centered 4"
                        self.assertEqual(result.screen[begin + 1], not missed)
        delays = {(MISS, 140), ("second-retaps-a4 6", 130)}
        self.assertEqual(removed["Selective"], delays)
        self.assertEqual(removed["Growth"], delays)
        self.assertEqual(removed["Wait"], delays | {("centered 4", 130),
                                                   ("second-retaps-a4 4", 251),
                                                   ("second-retaps-a4 5", 257)})

    def test_only_the_next_scan_can_confirm(self):
        start, frames = self.miss
        tap = slice(*wide_tap(frames))
        for amount in (0, 13, 14):
            trial = reduce_second(start, frames, amount)
            result = replay(start, trial)
            self.assertEqual(result["Selective"].screen[tap], (False, True, True, True))
            expected = (False,) * 4 if amount == 14 else (False, True, True, True)
            self.assertEqual(result["Growth"].screen[tap], expected)
        weak = weakened(start, frames)
        self.assertEqual(replay(start, weak)["Growth"].screen[tap], (False, True, True, True))

    def test_overshoot_no_retroactive_reports(self):
        start, frames = self.miss
        for label, trial, span in overshoots(start, frames):
            results = replay(start, trial)
            self.assertFalse(any(control(start, trial).screen[span]))
            self.assertEqual(results["Either"].screen[span], (True, label != "One scan", False))
            for rule in ("Wait", "Selective", "Growth"):
                confirmed = label == "Rising" or (label == "Repeated" and rule != "Growth")
                self.assertEqual(results[rule].screen[span], (False, confirmed, False))
                prefix = replay(start, trial[:-2])[rule]
                self.assertEqual(prefix.peaks, results[rule].peaks[:-2])

    def test_disturbance_duration_and_strength(self):
        self.assertEqual(sweep(*self.split, -128, 160, 1), (0, 109, 0, 0, 0))
        self.assertEqual(sweep(*self.split, -128, 160, 2), (0, 109, 109, 109, 0))
        self.assertEqual(sweep(*self.split, -128, 160, 2, 32), (0, 109, 109, 109, 52))
        self.assertEqual(sweep(*self.split, -256, 208, 1), (0, 109, 0, 105, 105))
        start, frames = self.split
        _, quiet = rebound(frames)
        for peak, extra, expected in ((-128, 160, [111, 110, 110, 0]),
                                      (-256, 208, [111, 110, 111, 111])):
            trial = disturbance(start, frames, quiet, peak, extra)
            self.assertFalse(any(control(start, trial).screen[quiet]))
            self.assertEqual([sum(r.screen[quiet]) for r in replay(start, trial).values()], expected)

    def test_centered_tap_and_release(self):
        start, frames = self.center
        for label, trial, tail in after_lift(start, frames):
            for rule, result in replay(start, trial).items():
                self.assertEqual(sum(result.screen[:tail.start]), int(rule != "Wait"), label)
                self.assertFalse(any(result.screen[tail]), label)
