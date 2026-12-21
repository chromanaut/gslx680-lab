import unittest

from lab.baseline import starts
from lab.centered_retaps import interval
from lab.retap_confirm import disturbances
from lab.retap_continuation import after_lift, replay, returning
from lab.retap_timing import replay as timing, stress, weakened
from lab.short_gap import MISS, SPLIT, replay as control, wide_tap


class ContinuationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.centered = list(starts("centered-retaps-a4"))[1::2]
        cls.miss = list(starts("neighborhood-touch-a4"))[4]
        cls.split = list(starts("second-retaps-a4"))[4]

    def test_real_returns(self):
        for n, (start, frames) in enumerate(self.centered, 1):
            _, begin, end = interval(frames)
            variants = replay(start, frames)
            baseline = timing(start, frames)["Sustained"]
            self.assertEqual(variants["Sustained"], baseline)
            for rule, result in variants.items():
                if n != 4 or rule == "Sustained":
                    self.assertEqual(result, baseline)
                    continue
                self.assertEqual(result.peaks[begin:end], (254, 277, 307))
                self.assertEqual(result.screen[:begin], baseline.screen[:begin])
                self.assertEqual(result.screen[end:], baseline.screen[end:])
                self.assertFalse(any(result.home))
        for n, expected in ((6, (218, 240, 254, 51)), (8, (164, 177, 158, 109))):
            start, frames = self.centered[n - 1]
            _, begin, end = interval(frames)
            for result in replay(start, frames).values():
                self.assertEqual(result.peaks[begin:end], expected)

    def test_prior_controls(self):
        for result in replay(*self.split).values():
            self.assertTrue(all(result.screen[-16:]))
        start, frames = self.miss
        begin, end = wide_tap(frames)
        for result in replay(start, weakened(start, frames)).values():
            self.assertTrue(all(result.screen[begin:end]))
        for name, scan, peak in (("neighborhood-touch-a4-higher", 479, 196),
                                 ("follow-touch-a4", 320, 247)):
            start, frames = list(starts(name))[1]
            i = next(i for i, f in enumerate(frames) if f.scan == scan)
            for result in replay(start, frames).values():
                self.assertEqual(result.peaks[i], peak)

    def test_independent_ordinary_path(self):
        start, frames = list(starts("combined-touch"))[1]
        ordinary = control(start, frames)
        for result in replay(start, frames).values():
            self.assertEqual(result.state, ordinary.state)
            self.assertEqual(result.shifts, ordinary.shifts)
            self.assertEqual(result.home, ordinary.home)
            self.assertEqual(result.screen, ordinary.screen)

    def test_old_disturbances(self):
        for name, (start, frames) in ((MISS, self.miss), (SPLIT, self.split)):
            for label, changed, span in disturbances(name, start, frames):
                hits = 111 if label in ("Partial pair, 1 extra", "Partial pair, 2 extra") else 0
                for result in replay(start, changed).values():
                    self.assertEqual(sum(result.screen[span]), hits, label)
        pulse, delayed, simultaneous = stress(*self.split, project=replay)
        self.assertEqual(pulse[1], [1] * 4)
        self.assertEqual(delayed[1], [0] * 4)
        self.assertEqual(simultaneous[1], [111] * 4)

    def test_fading_disturbance_and_real_lift(self):
        # No continuation rule may alter the first scan of a false onset
        # or borrow an earlier confirmation after contact has ended.
        for (start, frames), simulate, expected in (
                (self.split, returning, [[1, 111, 111, 1], [1, 111, 111, 111]]),
                (self.centered[3], after_lift, [[0, 1, 0, 0], [0, 1, 1, 0], [0, 24, 24, 24]])):
            for (label, changed, span), counts in zip(simulate(start, frames), expected, strict=True):
                self.assertFalse(any(control(start, changed).screen[span]))
                for result, count in zip(replay(start, changed).values(), counts, strict=True):
                    actual = result.screen[span]
                    self.assertEqual(actual, (True,) * count + (False,) * (len(actual) - count), label)
