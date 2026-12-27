"""Experiment 185. Compare swipe continuity without changing stored reports."""

import unittest
from types import SimpleNamespace

from lab import swipe_grid as grid
from lab.baseline import starts_from_log
from lab.paths import EXAMPLES


class SwipeGridTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.strokes = list(grid.strokes(EXAMPLES / "swipe-grid-a4.log.gz"))

    def test_untouched(self):
        starts = list(starts_from_log(EXAMPLES / "swipe-grid-idle-a4.log.gz", expected="retry-idle"))
        rows = [f for _, frames in starts[1::2] for f in frames]
        self.assertEqual(len(rows), 2050)
        self.assertEqual(max(f.screen_peak for f in rows), 32)
        self.assertFalse(grid.project(rows, 100, 100))

    def test_original_gate_matches_every_report(self):
        self.assertEqual(len(self.strokes), 12)
        missing = []
        neighbors = []
        for _, frames in self.strokes:
            hits = grid.project(frames, 180, 180)
            self.assertEqual(hits, [f.scan for f in frames if f.snapshot[0]])
            for gap in grid.gaps(hits):
                for i in gap:
                    frame = frames[i - frames[0].scan]
                    missing.append(frame.screen_peak)
                    neighbors.append(grid.neighbor(frame))
        self.assertEqual((min(neighbors), max(neighbors)), (87, 174))
        self.assertEqual((len(missing), min(missing), max(missing)), (23, 104, 176))
        self.assertEqual(grid.score(self.strokes, 180, 180), grid.Score(5, 10, 23))

    def test_continuation_and_global_cutoffs(self):
        self.assertEqual(grid.score(self.strokes, 180, 140), grid.Score(1, 1, 7, 6, 3))
        self.assertEqual(grid.score(self.strokes, 140, 140), grid.Score(4, 8, 8, 7, 8, 5))
        self.assertEqual(grid.score(self.strokes, 180, 100), grid.Score(later=8, longest=11))

    def test_only_an_existing_contact_can_continue(self):
        frames = [SimpleNamespace(scan=i, screen_peak=p)
                  for i, p in enumerate([140, 180, 140, 139, 140, 180, 0])]
        self.assertEqual(grid.project(frames, 180, 140), [1, 2, 5])
        self.assertEqual(grid.gaps([1, 2, 5]), [range(3, 5)])
