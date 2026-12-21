import unittest

from lab.guarded_retaps import grid_recordings
from lab.retap_home import Trial
from lab.retap_neighbor_rise import center_case, replay as previous
from lab.retap_reference import Reference, before_tap, quiet_runs, replay
from lab.retap_release import disturb, injections, margin


class RetapReferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        selected = {(90, 6), (94, 3), (96, 3), (96, 6)}
        cls.trials = {args[:2]: Trial(*args) for args in grid_recordings() if args[:2] in selected}

    def test_recorded_tap_starts_one_scan_earlier(self):
        t = self.trials[96, 3]
        begin, end = t.tap
        self.assertEqual(t.frames[begin].scan, 620)
        rows = replay(t.start.channels, t.frames)
        self.assertEqual(rows[begin:end + 1], [
            (False, False), (False, True), (True, True), (True, True), (True, True), (False, False)])
        self.assertEqual([f.scan for f, (a, b) in zip(t.frames, rows, strict=True) if a != b], [621])

    def test_rejection_expires_and_cannot_extend_a_press(self):
        anchor = (-300,) * 4 + (0,) * 6
        disturbed = (0,) * 10
        raw = dict.fromkeys((62, 52, 57, 67, 66, 56, 72, 77, 42, 82), 0)
        extra = raw, {62: 300, 52: 200, 57: 200, 67: 200}, True
        rule = Reference(True, anchor)
        self.assertFalse(rule.step(disturbed, False, extra))
        self.assertTrue(rule.pending)
        self.assertEqual(rule.anchor, anchor)
        self.assertFalse(rule.step(disturbed, False, extra))
        self.assertFalse(rule.pending)
        self.assertEqual(rule.anchor, disturbed)

        active = Reference(True, anchor, active=True)
        self.assertFalse(active.step(disturbed, False, extra))
        self.assertFalse(active.pending)
        self.assertEqual(active.anchor, disturbed)

    def test_taps_after_rejection_and_one_clear_scan(self):
        for exp, scans in ((90, 3), (96, 5)):
            for short in (False, True):
                n = 1 if short else scans
                self.assertEqual(list(before_tap(self.trials[exp, 6], shorten=short)), [
                    (1, 1, (0, 0), (n, n)), (1, 0, (0, 0), (0, n)),
                    (2, 0, (0, 0), (0, 0)), (3, 0, (0, 0), (0, 0))])

    def test_early_press_after_two_returns(self):
        t = self.trials[94, 3]
        self.assertEqual(list(before_tap(t)), [
            (1, 1, (0, 0), (5, 5)), (1, 0, (1, 1), (5, 5)),
            (2, 0, (0, 1), (0, 5)), (3, 0, (0, 0), (0, 0))])
        frames, shift, _ = center_case(t)
        i = t.tap[0] - 2
        original = disturb(t.start.channels, frames, i, dict.fromkeys(shift, 0), 2, model=previous)
        tested = disturb(t.start.channels, frames, i, dict.fromkeys(shift, 0), 2, model=replay)
        self.assertEqual([r[3] for r in original], [r[0] for r in tested])
        self.assertEqual(tested[i:i + 2], [(False, False), (False, True)])

    def test_consecutive_quiet_returns(self):
        runs = [(exp, *row) for exp, n in ((90, 6), (94, 3), (96, 6))
                for row in quiet_runs(self.trials[exp, n])]
        self.assertEqual([sum(n == length for _, _, n, _ in runs) for length in (1, 2, 3)],
                         [1947, 1941, 1935])
        self.assertEqual([r for r in runs if any(r[-1])],
                         [(94, 589, 2, (0, 1)), (94, 590, 1, (1, 1))])

    def test_previous_release_and_onset_controls(self):
        rows = list(injections(model=replay))
        self.assertEqual(len(rows), 74)
        self.assertEqual([r for r in rows if not r[2]], [(1, 526, False, 3, 1, (1, 1))] * 4)
        for _, _, tail, size, length, counts in rows:
            if tail:
                self.assertEqual(counts, (length, length) if size == 4 else (0, 0))
        self.assertEqual(list(margin(model=replay)), [
            (0, (False, False)), (6, (False, False)), (7, (True, True))])
