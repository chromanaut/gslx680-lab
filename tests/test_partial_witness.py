import unittest

from lab.combined_recovery import measure
from lab.guarded_retaps import grid_recordings
from lab.partial_rise import paired_frames
from lab.partial_witness import delayed_neighbor, marked, replay
from lab.retap_home import Trial
from lab.retap_reference import Reference


class PartialWitnessTests(unittest.TestCase):
    def test_only_an_uncorrected_neighbor_can_extend_a_partial_rise(self):
        channels = (62, 52, 57, 67, 66, 56, 72, 77, 42, 82)
        raw = dict.fromkeys(channels, 0)
        shifts = {62: 300, 52: 200, 57: 200}
        samples = tuple(raw.values())
        for rise, limit, keep in ((23, 24, False), (24, 24, True), (24, 64, False)):
            anchor = (-300, -64, -64, -rise) + samples[4:]
            rule = Reference(True, anchor, retain_partial=True, distant_limit=24, partial_limit=limit)
            self.assertFalse(rule.step(samples, False, (raw, shifts, False)))
            self.assertEqual(rule.pending, keep)
            self.assertEqual(rule.anchor, anchor if keep else samples)
            self.assertFalse(rule.step(samples, False, (raw, shifts, False)))
            self.assertFalse(rule.pending)
            self.assertEqual(rule.anchor, samples)

    def test_full_rise_without_independent_support_keeps_guard_behavior(self):
        raw = dict.fromkeys((62, 52, 57, 67, 66, 56, 72, 77, 42, 82), 0)
        extra = raw, {62: 300, 52: 200, 57: 200, 67: 200}, True
        anchor = (-300, -64, -64, -32) + (0,) * 6
        for rule in (Reference(True, anchor), Reference(True, anchor, retain_partial=True, partial_limit=64)):
            self.assertFalse(rule.step(tuple(raw.values()), False, extra))
            self.assertTrue(rule.pending)

    def test_marked_retaps_and_both_lift_controls(self):
        rows = marked()
        for n, row in enumerate(rows, 1):
            self.assertIsNone(row.issue)
            self.assertFalse(any(s.early or s.late or s.split for s in row.scores))
            if n == 6:
                self.assertEqual([s.scans for s in row.scores], [0, 0, 3, 3, 3])
                self.assertTrue(all(s.short for s in row.scores[2:]))
            else:
                self.assertEqual(len(set(row.scores)), 1)

    def test_lite_gain_is_inside_the_tap_with_and_without_home(self):
        trial = next(Trial(*a) for a in grid_recordings() if a[:2] == (94, 3))
        for home in (False, True):
            for cells in ((52, 62, 67), (57, 62, 67)):
                frames = paired_frames(trial, cells, 1, home=home)
                columns = replay(trial.start, frames)
                _, guard, _, weak, strong = columns
                self.assertEqual(guard, strong)
                changes = [f.scan for f, a, b in zip(frames, guard, weak, strict=True) if a != b]
                self.assertEqual(changes, [591, 592, 593, 594, 595])
                scores = measure(columns, *trial.tap, trial.lift)
                self.assertTrue(scores[1].missed and scores[3].full and scores[3].clean)

    def test_delayed_third_neighbor_can_still_fool_both_checks(self):
        self.assertEqual(list(delayed_neighbor()), [
            (False, (62, 67, 72), (0, 0, 3, 3, 0)),
            (False, (62, 67), (0, 0, 3, 3, 3)),
            (True, (62, 67, 72), (0, 0, 3, 3, 0)),
            (True, (62, 67), (0, 0, 3, 3, 3)),
        ])
