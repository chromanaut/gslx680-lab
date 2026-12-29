"""Experiment 199. Direction checks for weak-to-ordinary returns."""

import unittest

from lab import swipe_direction as replay
from lab.confirmed_retry import Confirmed
from lab.coordinates import GRID, PITCH
from lab.distant_probe import grid
from lab.margin_probe import predictions
from lab.paths import EXAMPLES
from lab.swipe_continuation import project
from lab.swipe_tap_onsets import fresh_taps
from lab.swipe_weak import WEIGHTED, controls


def point(index, strength):
    row = list(grid())
    row[GRID[index]] = strength
    row[GRID[index + 1]] = 64
    return tuple(row)


class SwipeDirectionTests(unittest.TestCase):
    def test_rotation_and_boundaries(self):
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            start, weak = (-dx, -dy), (0, 0)
            for check in replay.DIRECTIONS:
                self.assertTrue(check(start, weak, weak))
                self.assertTrue(check(weak, weak, start))
            self.assertTrue(replay.cone(start, weak, (dx - dy, dy + dx)))
            self.assertFalse(replay.cone(start, weak, (dx + 2 * dy, dy - 2 * dx)))
            self.assertTrue(replay.forward(start, weak, (dx + 2 * dy, dy - 2 * dx)))
            self.assertFalse(replay.forward(start, weak, (dy, -dx)))
            self.assertFalse(replay.forward(start, weak, start))

    def test_short_step_guard(self):
        length = PITCH // 4
        self.assertTrue(replay.guarded((0, 0), (length, 0), (1, 0)))
        self.assertTrue(replay.guarded((1, 0), (length, 0), (0, 0)))
        self.assertFalse(replay.guarded((0, 0), (length, 0), (0, 0)))

    def test_release_uses_last_step_and_keeps_one_scan_buffer(self):
        # Down, then right, then down. The last turn is 90 degrees even
        # though the overall stroke still travels downward.
        rows = [point(12, 240), point(22, 150), point(23, 150), point(33, 220),
                grid(), grid(), grid()]
        before = list(predictions(rows, model=Confirmed()))
        self.assertTrue(WEIGHTED.replay(rows, before)[2].bridged)
        for check in replay.DIRECTIONS:
            out = list(project(rows, before, "Motion", accept=WEIGHTED.accept, direction=check))
            self.assertEqual([o.pulse for o in out], [False, True, True, True, True, True, False])
            self.assertTrue(out[2].bridged)
            self.assertEqual(out[3].report, ([], False, False))
            self.assertEqual(out[4].report, before[3].report)
        with self.assertRaisesRegex(ValueError, "buffered"):
            list(project(rows, before, "Motion", direction=replay.cone))

    def test_controls_and_sensitivity(self):
        self.assertEqual(len(list(controls(rules=replay.RULES))), 39)
        rows = list(replay.perturbations())
        self.assertEqual(len(rows), 10)
        self.assertEqual([(n, scan, counts["forward"], counts["cone"])
                          for n, scan, counts in rows if any(counts.values())],
                         [(3, 768, 2, 6), (10, 522, 0, 3)])
        self.assertFalse(any(counts["guarded"] for _, _, counts in rows))

    def test_normal_taps_at_recorded_positions(self):
        path = EXAMPLES / "tap-onsets-a4.log.gz"
        normal = [tap for label, tap in fresh_taps(path, log=lambda *args: None) if label == "Normal tap."]
        # Only taps 5 and 8 joined after the weight check in Experiment 198.
        result = replay.score([normal[4], normal[7]], translate=False)
        self.assertEqual(result["cases"], 36)
        self.assertEqual(result["weight"], 4)
        for check in replay.DIRECTIONS:
            self.assertEqual(result[check.__name__], 1)
            self.assertEqual(result[check.__name__, 1], 1)
