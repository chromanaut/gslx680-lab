import unittest
from dataclasses import replace

from lab.baseline import starts
from lab.coordinates import THRESHOLD
from lab.early_contact import compare, controls, pulse
from lab.recovery import CLOSED
from lab.short_gap import replay, wide_tap


class EarlyContactTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trials = [trial for log in ("follow-touch-a4", "centered-retaps-a4")
                      for trial in list(starts(log))[1::2]]

    def test_first_bottom_report_closes_recovery(self):
        rows = list(controls())
        self.assertEqual(len(rows), 16)
        self.assertEqual([(n, local, edge[0].scan, edge[0].screen_peak, len(edge))
                          for _, n, local, edge in rows if edge],
                         [(5, 186, 20, 213, 41), (6, 184, 23, 186, 24),
                          (7, 182, 25, 205, 20), (8, 183, 17, 185, 14)])

    def test_repeated_taps(self):
        rows = [compare(start, frames) for start, frames in self.trials]
        self.assertEqual([r.ordinary for r in rows], [3, 4, 4, 5, 4, 4, 3, 3, 4, 0, 4, 3, 3, 0])
        self.assertEqual([r.early for r in rows], [0, 0, 0, 0, 0, 1, 2, 0, 0, 0, 3, 3, 3, 0])
        self.assertEqual(sum(r.scans for r in rows), 52)
        same = [r for r in rows if r.held in r.returned]
        self.assertEqual((len(same), sum(r.ordinary > 0 for r in same), sum(r.early > 0 for r in same)),
                         (8, 8, 2))
        self.assertEqual((rows[0].peak, rows[0].early_peak), (440, 57))

    def test_threshold_and_timing(self):
        for start, frames in self.trials:
            base = replay(start, frames)
            begin, end = wide_tap(frames)
            tap = slice(begin, end)
            weak = pulse(start, frames, frames[0].scan, THRESHOLD - 1)
            self.assertEqual((weak.state, weak.shifts[1:], weak.screen, weak.home),
                             (base.state, base.shifts, base.screen, base.home))
            raw = tuple(max(0, *f.samples[:start.width]) for f in frames[tap])
            for scan in (17, 20, 23, 25):
                self.assertTrue(frames[scan - frames[0].scan].down)
                triggered = pulse(start, frames, scan)
                self.assertEqual(triggered.state, CLOSED)
                self.assertEqual(triggered.peaks[tap], raw)
                self.assertFalse(any(triggered.home))
            if base.state != CLOSED:
                # The decision scan is still vulnerable. The following scan
                # can block additions but cannot undo the original correction.
                self.assertEqual(pulse(start, frames, base.state).state, CLOSED)
                later = pulse(start, frames, base.state + 1)
                self.assertEqual(later.state, base.state)
                self.assertEqual(later.shifts[1:], base.shifts)

    def test_invalid_pulse_and_control_mismatch(self):
        start, frames = self.trials[0]
        with self.assertRaisesRegex(ValueError, "outside"):
            pulse(start, frames, frames[0].scan - 1)
        begin, _ = wide_tap(frames)
        changed = frames.copy()
        changed[begin] = replace(frames[begin], screen_peak=frames[begin].screen_peak + 1)
        with self.assertRaisesRegex(ValueError, "disagree"):
            compare(start, changed)
