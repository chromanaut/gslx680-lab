import unittest

from lab.guarded_retaps import grid_recordings
from lab.partial_growth import replay
from lab.partial_rise import paired_frames
from lab.partial_witness import delayed_neighbor, marked
from lab.retap_home import Trial
from lab.retap_reference import Reference


class PartialGrowthTests(unittest.TestCase):
    def test_growth_applies_once_and_only_to_partial_retries(self):
        raw = dict.fromkeys((62, 52, 57, 67, 66, 56, 72, 77, 42, 82), 0)
        shifts = {62: 300, 52: 200, 57: 200}
        anchor = (-300, -64, -64, -24) + (0,) * 6
        for growth in (0, 63, 64):
            rule = Reference(True, anchor, retain_partial=True, distant_limit=24,
                             partial_limit=24, partial_growth=64)
            self.assertFalse(rule.step(tuple(raw.values()), False, (raw, shifts, False)))
            self.assertEqual(rule.required_peak, 364)
            later = raw | {62: growth, 67: 8}
            samples = tuple(later.values())
            self.assertEqual(rule.step(samples, False, (later, shifts, False)), growth >= 64)
            self.assertIsNone(rule.required_peak)
            self.assertFalse(rule.pending)
            self.assertEqual(rule.anchor, anchor if growth >= 64 else samples)

    def test_full_rise_retry_does_not_require_growth(self):
        raw = dict.fromkeys((62, 52, 57, 67, 66, 56, 72, 77, 42, 82), 0)
        shifts = {62: 300, 52: 200, 57: 200, 67: 200}
        # Keep a quiet majority when the fifth electrode starts rising.
        raw.update({43: 0, 83: 0})
        anchor = (-300, -64, -64, -32) + (0,) * 8
        rule = Reference(True, anchor, retain_partial=True, distant_limit=24,
                         partial_limit=24, partial_growth=64)
        self.assertFalse(rule.step(tuple(raw.values()), False, (raw, shifts, False)))
        self.assertTrue(rule.pending)
        self.assertIsNone(rule.required_peak)
        later = raw | {72: 24}
        self.assertTrue(rule.step(tuple(later.values()), False, (later, shifts, False)))

    def test_ordinary_contact_clears_pending_growth(self):
        rule = Reference(True, (0,), pending=True, required_peak=364)
        self.assertTrue(rule.step((181,), True, None))
        self.assertIsNone(rule.required_peak)
        self.assertFalse(rule.pending)

    def test_marked_gain_and_lift_controls_match_witness(self):
        rows = marked(model=replay)
        for row in rows:
            self.assertIsNone(row.issue)
            self.assertEqual(row.scores[-2:], (row.scores[3],) * 2)
        self.assertEqual([s.scans for s in rows[5].scores[-2:]], [3, 3])

    def test_growth_loses_the_disturbed_lite_tap(self):
        trial = next(Trial(*a) for a in grid_recordings() if a[:2] == (94, 3))
        for home in (False, True):
            for cells in ((52, 62, 67), (57, 62, 67)):
                frames = paired_frames(trial, cells, 1, home=home)
                _, guard, _, witness, _, grow, strong = replay(trial.start, frames)
                self.assertEqual(grow, guard)
                self.assertEqual(strong, guard)
                lost = [f.scan for f, a, b in zip(frames, witness, grow, strict=True) if a and not b]
                self.assertEqual(lost, [591, 592, 593, 594, 595])

    def test_rising_disturbance_can_pass_both_checks(self):
        for growth in (0, 80):
            cases = list(delayed_neighbor(model=replay, growth=growth))
            self.assertEqual(len(cases), 4)
            for home, cells, counts in cases:
                with self.subTest(growth=growth, home=home, cells=cells):
                    self.assertEqual(counts[1], 0)
                    self.assertEqual(counts[-2:], (3, 3) if growth else (0, 0))
