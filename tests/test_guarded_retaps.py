import unittest

from lab.centered_retaps import Sample
from lab.guarded_retaps import (
    ScreenPause, changes, compare, controls, full_grid, marked, measure, missed, rebounds, replay, support,
)
from lab.pause_recovery import held
from lab.retap_confirm import inject


class GuardedRetapTests(unittest.TestCase):
    def test_threshold_and_physical_neighbors(self):
        # 66 is adjacent to 62 in physical order. Channel 63 is not.
        raw = {62: -20, 66: 64, 63: 110}
        self.assertEqual(support(raw, {62: 200}), (False, False))
        raw[66] = 65
        self.assertEqual(support(raw, {62: 199}), (False, False))
        self.assertEqual(support(raw, {62: 200}), (True, True))
        self.assertEqual(support(raw, {62: 200, 66: 100}), (True, False))

    def test_full_grid_retaps(self):
        rows = list(full_grid())
        self.assertEqual(len(rows), 18)
        self.assertEqual(sum(size for _, _, size, _ in rows), 70)
        self.assertEqual([r for exp, n, _, r in rows if exp == 96], [
            (6, 6, 6, 6, 6), (0, 0, 5, 5, 5), (3, 3, 5, 5, 3),
            (3, 3, 4, 4, 3), (7, 7, 7, 7, 7), (5, 5, 5, 5, 5)])
        totals = zip(*(counts for _, _, _, counts in rows), strict=True)
        self.assertEqual([(sum(v > 0 for v in group), sum(group)) for group in totals],
                         [(9, 48), (11, 58), (12, 64), (12, 66), (12, 63)])

    def test_marked_early_pulse_and_original_starts(self):
        totals = zip(*marked(), strict=True)
        self.assertEqual([(sum(v > 0 for v in group), sum(group)) for group in totals],
                         [(5, 12), (12, 44), (9, 30), (12, 44), (12, 44)])
        self.assertEqual(list(changes()), [("short-retaps-a4 10", 818, True)])

    def test_centered_rebound_and_partial_return(self):
        start, frames = held("centered-retaps-a4")[5]
        i = 136 - frames[0].scan
        for values in ({62: -416}, {62: -415}, {62: 0}, {52: 0, 62: 0}):
            trial = frames[:i] + [inject(start, frames[i], values)]
            self.assertFalse(any(run[-1] for run in compare(start.channels, trial)))

        channels, data, _ = list(controls())[2]  # Lite trial 6, experiment 88
        i = 387 - data[0].scan
        row = list(data[i].samples)
        for c, v in {62: -381, 52: -306, 67: -156}.items():
            row[channels.index(c)] = v
        runs = compare(channels, data[:i] + [Sample(387, tuple(row))])
        self.assertEqual([r[-1] for r in runs], [False, True, False, True, True])

    def test_screen_and_home_drops(self):
        channels = (66, 52, 62, 2, 7, 140)
        for group in ((52, 62), (140,), (2, 7)):
            contact = (300, 0, 0, 0, 0, 0)
            drop = tuple(-244 if c in group else 0 for c in channels)
            frames = [Sample(i, row) for i, row in enumerate([contact] + [drop] * 5 + [(0,) * 6], 17)]
            runs = compare(channels, frames)
            far = group == (2, 7)
            self.assertEqual([r[-1] for r in runs], [False, far, False, far, far])
            self.assertFalse(any(replay(channels, frames).home))

    def test_zero_returns_after_bottom_taps(self):
        data = list(controls())
        self.assertEqual([measure(*row) for row in data[:4]], [
            (4, 4, 4, 4, 4), (0, 3, 3, 3, 3), (0, 5, 0, 5, 5), (4, 4, 4, 4, 4)])
        counts = zip(*(rebounds(*row) for row in data), strict=True)
        self.assertEqual([tuple(map(sum, zip(*group, strict=True))) for group in counts],
                         [(4084, 0), (6450, 0), (3594, 0)])

    def test_missed_tap_has_an_unshifted_neighbor(self):
        start, frames = held("distant-movement-a4lite")[1]
        rule = ScreenPause(start.channels, frames[0].scan - 1)
        for f in frames:
            if f.scan == 618:
                break
            rule.step(f.scan, f.samples)
        self.assertEqual(rule.state, 405)
        self.assertEqual({c: v for c, v in enumerate(rule.shift) if v}, {52: 249, 62: 672, 67: 183})
        tap = [f for f in frames if 618 <= f.scan <= 622]
        for f in tap:
            levels = [a + b for a, b in zip(f.samples, rule.shift, strict=True)]
            self.assertEqual(levels.index(max(levels)), 62)
        self.assertEqual([max(f.samples[56], f.samples[66]) for f in tap], [66, 125, 168, 168, 70])

    def test_single_and_paired_false_presses_before_missed_tap(self):
        quiet = (False,) * 5
        self.assertEqual(list(missed()), [
            ({62: 0}, quiet), ({62: 64}, quiet), ({62: 65}, (False, False, True, True, False)),
            ({62: 0, 66: 64}, quiet), ({62: 0, 66: 65}, (False, False, True, True, True))])
