import unittest
from dataclasses import replace

from lab.four_scan import proposal, replace_tap
from lab.four_scan_rise import paired_trials, replay
from lab.guarded_retaps import grid_recordings
from lab.pause_recovery import held
from lab.retap_confirm import inject
from lab.retap_continuation import cases
from lab.short_gap import wide_tap


class FourScanRiseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.start, cls.frames = held("centered-retaps-a4")[7]
        cls.begin, cls.end = wide_tap(cls.frames)

    def test_only_two_recorded_gains(self):
        gains = []
        starts = 0
        for name, start, frames, _ in cases():
            starts += 1
            base, rise, level = replay(start, frames)
            self.assertEqual(rise, level, name)
            self.assertEqual((base.home, base.state, base.shifts),
                             (level.home, level.state, level.shifts), name)
            for f, old, new in zip(frames, base.peaks, level.peaks, strict=True):
                if name == "second-retaps-a4 7" and f.scan == 797:
                    self.assertGreaterEqual(new, 180)
                if old != new:
                    self.assertTrue(old < 180 <= new and f.down, (name, f.scan))
                    gains.append((name, f.scan))
        self.assertEqual(starts, 97)
        self.assertEqual(gains, [("centered 4", n) for n in range(130, 133)] +
                         [("centered 8", n) for n in range(129, 133)])

    def test_first_scan_and_deadline(self):
        start, frames = self.start, self.frames
        begin = self.begin
        trial = frames[:begin + 1]
        trial[begin] = inject(start, trial[begin], {52: -37})
        base, rise, level = replay(start, trial)
        self.assertFalse(base.screen[-1])
        self.assertTrue(rise.screen[-1] and level.screen[-1])
        for remaining in (0, 1, 2):
            # Pad with idle scans so the decision falls at or just before expiry.
            pad = 1024 - remaining - begin
            quiet = replace(frames[0], samples=(0,) * len(start.channels))
            padded = [replace(f, scan=frames[0].scan + i)
                      for i, f in enumerate([quiet] * pad + frames[:self.end])]
            self.assertEqual(proposal(start, padded)[0], begin + pad - 1)
            for result in replay(start, padded)[1:]:
                self.assertEqual(sum(result.screen), remaining)

    def test_immediate_disturbance_and_no_late_start(self):
        for length in (1, 4):
            for extra in (64, 143, 160, 194, 195):
                trial, span = replace_tap(self.start, self.frames, -128, extra, length)
                base, rise, level = replay(self.start, trial)
                self.assertFalse(any(base.screen[span]))
                self.assertEqual(sum(rise.screen[span]), length)
                self.assertEqual(sum(level.screen[span]), length if extra == 195 else 0)
                self.assertFalse(level.screen[-1])
        trial, _ = replace_tap(self.start, self.frames, -128, 143, 1)
        trial[self.begin + 1:] = self.frames[self.begin + 1:self.end]
        self.assertFalse(any(replay(self.start, trial)[2].screen))

    def test_lite_and_lift_controls(self):
        taps = 0
        for _, _, start, frames, _, _, tap in grid_recordings():
            base, rise, level = replay(start, frames)
            self.assertEqual(base, rise)
            self.assertEqual(base, level)
            taps += sum(level.screen[slice(*tap)])
        self.assertEqual(taps, 48)
        for log in ("lift-control-a4", "lift-control-repeat-a4"):
            for start, frames in held(log):
                lift = next(i for i, f in enumerate(frames) if not f.down)
                base, rise, level = replay(start, frames)
                self.assertEqual(base, rise)
                self.assertEqual(base, level)
                self.assertFalse(any(level.screen[lift:]))

    def test_paired_disturbances_unchanged(self):
        runs = list(paired_trials())
        self.assertEqual(len(runs), 90)
        self.assertEqual(sum(home for home, *_ in runs), 45)
