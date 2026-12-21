import unittest

from lab.baseline import starts
from lab.idle_rises import gained_onsets
from lab.peaks import NEIGHBORS
from lab.retap_coverage import first, masks, refit, signal, target, visible
from lab.short_gap import wide_tap


class CoverageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.follow = list(starts("follow-touch-a4"))[1::2]
        cls.fixed = list(starts("neighborhood-touch-a4"))[1:]

    def test_keep_physical_neighbors(self):
        self.assertEqual([target(s) for s, _ in self.follow], [62, 92, 46, 52, 92, 42])
        self.assertEqual([target(s) for s, _ in self.fixed], [62] + [None] * 5)
        for start, _ in self.follow:
            c = target(start)
            for rows in (2, 3):
                for hidden, keep in masks(start.channels[:40], c, rows):
                    self.assertEqual(len(keep), 10 * rows)
                    self.assertIn(c, keep)
                    self.assertEqual(len(set(keep).intersection(NEIGHBORS[c])), 5)
                    self.assertFalse(set(keep).intersection(range(hidden, hidden + 10)))
                    self.assertNotIn(140, keep)

    def test_hidden_correction_partner(self):
        start, frames = self.follow[3]
        begin, end = wide_tap(frames)
        self.assertEqual(start.groups[0], {52: 464, 62: 408})
        self.assertEqual(start.rule.state, 134)
        self.assertEqual([f.screen_peak for f in frames[begin:end]], [516, 494, 499, 468, 356])
        for rows in (2, 3):
            keep = dict(masks(start.channels[:40], 52, rows))[60]
            self.assertTrue(all(visible(start, frames, keep)[begin:end]))
            ordinary, timed = refit(start, frames, keep)
            self.assertEqual(ordinary.state, 149)
            self.assertEqual(ordinary.peaks[begin:end], (127, 127, 121, 91, 3))
            self.assertEqual(ordinary.screen, timed.screen)
            self.assertFalse(any(timed.home))

    def test_hidden_hold_signals(self):
        for (start, frames), hidden, delay, lost in (
                (self.fixed[0], 50, None, 174), (self.follow[2], 30, 5, 6)):
            _, end = wide_tap(frames)
            hold = next(i for i in range(end, len(frames)) if frames[i].down)
            keep = dict(masks(start.channels[:40], target(start), 3))[hidden]
            fixed = visible(start, frames, keep)
            ordinary, timed = refit(start, frames, keep)
            self.assertEqual(ordinary.state, start.rule.state)
            self.assertEqual(timed.screen, fixed)
            self.assertEqual(first(fixed, hold, len(frames)), delay)
            self.assertEqual(sum(f.point is not None for f in frames) - sum(fixed), lost)

    def test_support_loss_with_unchanged_median(self):
        start, frames = self.follow[4]
        begin, end = wide_tap(frames)
        channels = start.channels[:40]
        c = target(start)
        keep = dict(masks(channels, c, 3))[80]
        changes = {j: frames[begin].samples[i] - frames[begin - 1].samples[i]
                   for i, j in enumerate(channels)}
        full, masked = signal(channels, c, changes), signal(keep, c, changes)
        self.assertEqual(full.drift, masked.drift)
        self.assertEqual((full.extra, masked.extra), (168, 6))
        self.assertTrue(full.supported())
        self.assertFalse(masked.supported())
        self.assertTrue(all(refit(start, frames, keep)[1].screen[begin:end]))

    def test_previous_misses_are_in_controller_reports(self):
        trials = list(starts("second-retaps-a4"))
        for (start, frames), scan, peak in (
                (trials[4], 251, 56), (trials[5], 257, 143), (trials[6], 130, 172),
                (self.fixed[3], 140, 106)):
            self.assertEqual([e[0] for e in gained_onsets(start, frames)], [scan])
            i = scan - frames[0].scan
            self.assertEqual(frames[i].screen_peak, peak)
            self.assertEqual(refit(start, frames, start.channels[:start.width])[0].peaks[i], peak)
            self.assertTrue(frames[i].down)
