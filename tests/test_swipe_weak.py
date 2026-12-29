"""Experiment 197. Separate measured gaps from transitions constructed in replay."""

import unittest
from collections import Counter

from lab import swipe_weak as replay
from lab.baseline import starts_from_log
from lab.coordinates import GRID, NOISE, PITCH
from lab.distant_probe import grid
from lab.paths import EXAMPLES


class SwipeWeakTests(unittest.TestCase):
    def test_idle(self):
        starts = list(starts_from_log(EXAMPLES / "swipe-weak-idle-a4.log.gz", expected="retry-idle"))
        frames = [f for _, rows in starts[1::2] for f in rows]
        self.assertEqual(len(frames), 2050)
        self.assertEqual(max(f.screen_peak for f in frames), 33)
        self.assertFalse(any(f.snapshot[-1] for f in frames))

    def test_local_weight_and_limits(self):
        weak = list(grid())
        weak[GRID[0]] = 160
        weak[GRID[11]] = NOISE
        weak[GRID[2]] = 150
        weak[140] = 500
        self.assertEqual(replay.weight(weak), 160 - NOISE)
        current = weak.copy()
        current[GRID[0]] += 90
        current[GRID[11]] += 38
        self.assertTrue(replay.WEIGHTED.accept(PITCH, weak, current))
        self.assertFalse(replay.WEIGHTED.accept(PITCH + 1, weak, current))
        current[GRID[11]] += 1
        self.assertTrue(replay.RISE.accept(PITCH, weak, current))
        self.assertFalse(replay.WEIGHTED.accept(PITCH, weak, current))
        current[GRID[11]] = NOISE
        current[GRID[0]] += 1
        self.assertFalse(replay.WEIGHTED.accept(PITCH, weak, current))

    def test_translate_whole_contact(self):
        tap = [grid(contact=(GRID[i], 140)) for i in (1, 2)]
        self.assertEqual(replay.align(tap, (32, 32)), [grid(contact=(GRID[i], 140)) for i in (0, 1)])
        with self.assertRaisesRegex(ValueError, "clipped"):
            replay.align(tap, (9 * PITCH + 32, 32))

    def test_prior_controls(self):
        self.assertEqual(Counter(replay.controls()), {
            "grid-a4": 12, "paced-a4lite": 12, "right-a4lite": 4,
            "holdout-a4lite": 3, "delivery-a4lite": 8,
        })

    def test_recordings_and_constructed_returns(self):
        gaps = []
        path = EXAMPLES / "swipe-weak-a4.log.gz"
        taps, landings = replay.recordings(path, log=lambda *args: gaps.append(args[2]))
        self.assertEqual(gaps, [10, 10, 9, 11, 8, 9, 8, 7])
        self.assertEqual([max(t[0][:140]) for t in taps], [348, 230, 341, 286, 340, 294, 282, 299])
        # Keep the weakest tap and an unresolved one-scan input in CI.
        for source, translate, peak, weight in ((taps[1], False, 0, 0), (taps[1], True, 12, 0),
                                                (landings[0], True, 12, 8)):
            counts = replay.challenge([source], translate=translate)
            self.assertEqual(counts["cases"], 18)
            for rule, joined in ((replay.RISE, peak), (replay.WEIGHTED, weight)):
                self.assertEqual(counts[rule.name, "joined"], joined)
                self.assertEqual(counts[rule.name, "separate"], 18 - joined)
