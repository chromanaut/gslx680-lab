"""Measured centered returns from experiment 75. Keep simulations separate."""

from statistics import median
import unittest

from lab import held
from lab.baseline import starts
from lab.centered_retaps import coverage, interval
from lab.coordinates import NOISE, THRESHOLD
from lab.paths import EXAMPLES
from lab.retap_confirm import replay as checks
from lab.retap_coverage import target
from lab.retap_timing import replay
from lab.short_gap import model


class MeasuredRetapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trials = list(starts("centered-retaps-a4"))[1::2]

    def test_clear_reference_and_idle_resets(self):
        result = held.replay(EXAMPLES / "centered-idle-a4.log.gz", lambda _: None)
        self.assertEqual(result, "follow idle  11/11 clear bands")
        data = list(starts("centered-idle-a4"))
        self.assertEqual([s.channels[0] for s, _ in data[1::2]], list(range(0, 101, 10)))
        frames = [f for _, fs in data for f in fs]
        self.assertEqual(len(frames), 1408)
        self.assertFalse(any(f.point is not None or f.down for f in frames))

    def test_coverage_and_reports(self):
        result = held.replay(EXAMPLES / "centered-retaps-a4.log.gz", lambda _: None)
        self.assertEqual(result, "follow retaps  6/8 clean retaps")
        self.assertEqual(len(self.trials), 8)
        for i, (start, frames) in enumerate(self.trials):
            with self.subTest(trial=i + 1):
                gap, begin, end = interval(frames)
                self.assertEqual(gap, [5, 6, 5, 5, 5, 5, 5, 4][i])
                self.assertEqual(target(start), [62, 62, 67, 52, 62, 62, 67, 52][i])
                channel = [62, 62, 67, 62, 67, 62, 62, 57][i]
                self.assertEqual(coverage(start, frames[begin:end]), {channel: 8})
                self.assertEqual(len(frames) - end, 24)
                self.assertFalse(any(f.home for f in frames))
                variants = checks(start, frames)
                timed = replay(start, frames, variants["Five"])["Sustained"]
                actual = tuple(f.screen_peak >= THRESHOLD for f in frames)
                self.assertEqual(variants["Five"].screen, actual)
                self.assertEqual(sum(actual[begin:end]), [3, 3, 4, 0, 4, 3, 3, 0][i])
                for rule in (variants["Pair"], variants["Away"], timed):
                    self.assertFalse(any(rule.screen[:begin] + rule.screen[end:]))
                    if i != 3:
                        self.assertEqual(rule.screen, actual)

    def test_five_scan_miss_and_rebound_check(self):
        start, frames = self.trials[3]
        _, begin, end = interval(frames)
        tap = slice(begin, end)
        self.assertEqual((frames[begin].scan, start.rule.state), (130, 138))
        self.assertEqual([f.peak for f in frames[tap]], [441, 436, 444])
        self.assertEqual([f.screen_peak for f in frames[tap]], [173, 173, 176])
        variants = checks(start, frames)
        self.assertEqual(variants["Pair"].peaks[tap], (254, 277, 307))
        timed = replay(start, frames, variants["Five"])["Sustained"]
        for rule in (variants["Away"], timed):
            self.assertEqual(rule.peaks[tap], (254, 173, 176))

        # Use only shifts already proposed before the return.
        provisional = model(start.channels, frames[0].scan - 1, allowance=NOISE)
        for f in frames[:begin]:
            provisional.step(f.scan, f.samples)
        self.assertEqual(provisional.state, 129)
        shifted = dict(zip(start.channels, provisional.shift, strict=True))
        self.assertEqual({c: v for c, v in shifted.items() if v}, {52: 328, 57: 195})
        relative = []
        for f in frames[tap]:
            samples = dict(zip(start.channels, f.samples, strict=True))
            background = median(samples[c] for c in start.channels[:start.width] if not shifted[c])
            relative.append(samples[52] - background)
        self.assertEqual(relative, [-99, -53.5, -47])

    def test_partial_return_and_four_scan_miss(self):
        _, frames = self.trials[5]
        _, begin, end = interval(frames)
        self.assertEqual([f.screen_peak for f in frames[begin:end]], [218, 240, 254, 51])
        self.assertEqual(frames[end - 1].peak, 245)
        start, frames = self.trials[7]
        _, begin, end = interval(frames)
        self.assertEqual((frames[begin].scan, start.rule.state), (129, 137))
        self.assertEqual([f.screen_peak for f in frames[begin:end]], [164, 177, 158, 109])
