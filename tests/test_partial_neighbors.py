import unittest

from lab.guarded_retaps import grid_recordings
from lab.partial_neighbors import controls, replay
from lab.partial_rise import paired_frames
from lab.partial_witness import marked
from lab.retap_home import Trial
from lab.retap_reference import Reference


class PartialNeighborTests(unittest.TestCase):
    def test_only_local_rises_since_the_partial_scan_count(self):
        # Keep a quiet majority. Electrode 42 is outside the peak's neighborhood.
        raw = dict.fromkeys(range(40, 80), 0)
        shifts = {62: 300, 52: 200, 57: 200}
        anchor = tuple((raw | {62: -300, 52: -64, 57: -64, 67: -24}).values())
        for rise in (23, 24):
            rule = Reference(True, anchor, retain_partial=True, distant_limit=24,
                             partial_limit=24, partial_neighbors=(2, 24))
            self.assertFalse(rule.step(tuple(raw.values()), False, (raw, shifts, False)))
            self.assertEqual(rule.partial_samples, tuple(raw.values()))
            # Add common movement, one strong neighbor and a distant rise.
            later = dict.fromkeys(raw, 12) | {67: 76, 42: 76, 72: 12 + rise}
            samples = tuple(later.values())
            self.assertEqual(rule.step(samples, False, (later, shifts, False)), rise == 24)
            self.assertIsNone(rule.partial_samples)
            self.assertFalse(rule.pending)
            self.assertEqual(rule.anchor, anchor if rise == 24 else samples)

    def test_quiet_or_ordinary_scan_consumes_the_retry(self):
        for active in (False, True):
            rule = Reference(True, (0,), pending=True, partial_neighbors=(2, 24), partial_samples=(1,))
            self.assertEqual(rule.step((181 if active else 0,), active, None), active)
            self.assertFalse(rule.pending)
            self.assertIsNone(rule.partial_samples)

    def test_only_two_at_24_keeps_the_marked_gain(self):
        rows = marked(model=replay)
        for row in rows:
            self.assertIsNone(row.issue)
            guard, witness = row.scores[1], row.scores[3]
            self.assertEqual(row.scores[-3:], (witness, guard, guard))
        self.assertEqual([s.scans for s in rows[5].scores[-3:]], [3, 0, 0])

    def test_falling_lite_peak_still_has_rising_neighbors(self):
        trial = next(Trial(*a) for a in grid_recordings() if a[:2] == (94, 3))
        for home in (False, True):
            for cells in ((52, 62, 67), (57, 62, 67)):
                frames = paired_frames(trial, cells, 1, home=home)
                columns = replay(trial.start, frames)
                self.assertEqual(columns[-3:], (columns[3],) * 3)
                gained = [f.scan for f, a, b in zip(frames, columns[1], columns[-3], strict=True) if b and not a]
                self.assertEqual(gained, [591, 592, 593, 594, 595])

    def test_delayed_and_broader_disturbances(self):
        cases = list(controls((0, 80)))
        self.assertEqual(len(cases), 24)
        expected = {(): (0, 0, 0), ((63, 40),): (3, 0, 0), ((63, 80), (73, 80)): (3, 3, 3)}
        for growth, added, home, cells, counts in cases:
            with self.subTest(growth=growth, home=home, cells=cells, added=added):
                self.assertEqual(counts[1], 0)
                self.assertEqual(counts[-3:], expected[added])
