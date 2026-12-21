import unittest

from lab.baseline import starts
from lab.short_gap import Settling, rebound, replay, wide_tap


class SettlingTests(unittest.TestCase):
    def test_first_sample_boundary(self):
        for first, allowance, accepted in ((-372, 64, True), (-371, 64, False),
                                           (-400, 0, False), (0, 64, False)):
            with self.subTest(first=first, allowance=allowance):
                rule = Settling((52, 57), 16, allowance)
                rule.step(17, [first] * 2)
                for scan in range(18, 21):
                    rule.step(scan, [-500] * 2)
                self.assertFalse(rule.state)
                rule.step(21, [-500] * 2)
                self.assertEqual(rule.state, 21 if accepted else 0)
                self.assertEqual(rule.step(22, [0, 0]), 436 if accepted else 0)

    def test_no_relaxation_for_home_or_unrelated_drops(self):
        # 52 and 53 are two physical columns apart.
        for channels in ((52, 53), (52, 140), tuple(range(50, 63))):
            rule = Settling(channels, 16, 64)
            for scan in range(17, 22):
                rule.step(scan, [-400 if scan == 17 else -500] * len(channels))
            self.assertFalse(rule.state)
            self.assertFalse(any(rule.shift))

    def test_ordinary_commit_and_join_stay_strict(self):
        rule = Settling((52, 57, 62, 67), 16, 64)
        for scan in range(17, 23):
            rule.step(scan, [-500, -500, -400 if scan == 17 else -500,
                             -400 if scan <= 18 else -500])
            if scan == 21:
                self.assertEqual(rule.shift, [436, 436, 0, 0])
        self.assertEqual(rule.shift, [436, 436, 436, 0])


class ShortGapTests(unittest.TestCase):
    def test_missed_tap_and_counterexample(self):
        start, frames = list(starts("neighborhood-touch-a4"))[4]
        begin, end = wide_tap(frames)
        self.assertEqual(frames[begin].scan, 140)
        original = replay(start, frames)
        self.assertEqual(original.state, 149)
        self.assertEqual(original.peaks[begin:end], (106, 133, 136, 118))
        self.assertLess(rebound(start, frames, begin), 180)
        for allowance in (0, 64):
            result = replay(start, frames, allowance=allowance)
            self.assertEqual(result.state, 139)
            self.assertEqual(result.peaks[begin:end], (501, 525, 517, 498))
            self.assertEqual(rebound(start, frames, begin, allowance=allowance), 621)

    def test_four_scan_regression_and_split_hold(self):
        trials = list(starts("second-retaps-a4"))
        start, frames = trials[7]
        i = next(i for i, f in enumerate(frames) if f.scan == 797)
        self.assertEqual(replay(start, frames).peaks[i], 195)
        self.assertEqual(replay(start, frames, stable=4).peaks[i], 159)
        self.assertEqual(replay(start, frames, allowance=64).peaks[i], 195)
        start, frames = trials[4]
        self.assertEqual(sum(replay(start, frames).screen[-16:]), 7)
        self.assertEqual(sum(replay(start, frames, allowance=0).screen[-16:]), 12)
        self.assertTrue(all(replay(start, frames, allowance=64).screen[-16:]))

    def test_all_follow_taps_and_first_hold_scan(self):
        for i, (start, frames) in enumerate(list(starts("follow-touch-a4"))[1::2]):
            result = replay(start, frames, allowance=64)
            begin, end = wide_tap(frames)
            self.assertTrue(all(result.screen[begin:end]))
            self.assertFalse(any(result.screen[:begin] + result.screen[end:end + 24]))
            self.assertFalse(any(result.home))
            if i == 0:
                onset = next(j for j, f in enumerate(frames) if f.scan == 320)
                self.assertEqual(result.peaks[onset], 247)

    def test_weak_last_scan_before_lift(self):
        start, frames = list(starts("neighborhood-touch-a4-higher"))[1]
        lift = next(i for i, f in enumerate(frames) if f.scan == 479)
        self.assertEqual(replay(start, frames, allowance=64).peaks[lift], 196)
