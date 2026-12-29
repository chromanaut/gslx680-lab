"""Experiment 198. Preserve hard tap cases and the swipe constraints they overlap."""

import unittest

from lab import swipe_tap_onsets as replay
from lab.baseline import starts_from_log
from lab.paths import EXAMPLES
from lab.swipe_weak import WEIGHTED, weight


class TapOnsetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.controls = list(replay.gaps())

    def test_swipe_limits(self):
        self.assertEqual(len(self.controls), 10)
        self.assertIn((10, 510, replay.Change(42, 58, 46), 23), self.controls)
        self.assertTrue(replay.Change(39, 42, 22).fits(replay.Change(42, 58, 46)))
        self.assertFalse(replay.Change(39, 42, 47).fits(replay.Change(42, 58, 46)))
        rises = [rise for _, _, _, rise in self.controls if rise is not None]
        self.assertEqual((len(rises), max(rises)), (8, 85))

    def test_original_lite_positions(self):
        taps = list(replay.lite_taps())
        self.assertEqual([weight(t[0]) for t in taps], [835, 1436, 1438, 433, 1296, 309, 931, 739])
        counts = replay.compare([taps[5]], self.controls, translate=False, log=lambda *args: None)
        self.assertEqual(counts["cases"], 18)
        self.assertEqual(counts[WEIGHTED.name], 4)
        self.assertEqual((counts["within"], counts["witness"], counts["next"]), (2, 1, 4))

    def test_reference_taps(self):
        taps = list(replay.gentle_taps("a4"))
        self.assertEqual([len(t) for t in taps], [1, 4, 3, 5, 6, 4])
        self.assertEqual([weight(t[0]) for t in taps], [267, 395, 468, 289, 121, 296])
        lite = list(replay.gentle_taps("a4lite"))
        self.assertEqual([len(t) for t in lite], [6, 6, 6, 7, 6, 7])
        counts = replay.compare([taps[0], taps[4], lite[3]], self.controls,
                                translate=True, log=lambda *args: None)
        self.assertEqual(counts["cases"], 54)
        self.assertEqual([counts["source", i] for i in (1, 2, 3)], [9, 18, 14])
        self.assertEqual(counts["single"], 9)

    def test_idle(self):
        path = EXAMPLES / "tap-idle-a4.log.gz"
        starts = list(starts_from_log(path, expected="retry-idle"))
        frames = [f for _, rows in starts[1::2] for f in rows]
        self.assertEqual(len(frames), 2050)
        self.assertEqual(max(f.screen_peak for f in frames), 31)
        self.assertFalse(any(f.snapshot[-1] for f in frames))

    def test_fresh_contacts(self):
        path = EXAMPLES / "tap-onsets-a4.log.gz"
        reports = []
        taps = list(replay.fresh_taps(path, log=lambda *args: reports.append(args)))
        self.assertEqual([line[-1] for line in reports if line[0] == "block"], [4, 6, 5, 6])
        self.assertEqual([line[1:3] for line in reports if line[0] == "below onset"],
                         [(117, 2), (150, 4), (165, 5)])
        gentle = [tap for cue, tap in taps if cue == "Gentle tap."]
        self.assertEqual([weight(t[0]) for t in gentle], [304, 374, 244, 240, 316, 323, 201, 346, 173])
        normal = [tap for cue, tap in taps if cue == "Normal tap."]
        self.assertEqual(len(normal), 12)
        # The fifth ordinary tap can fit inside a real swipe on all three measures.
        counts = replay.compare([normal[4]], self.controls, translate=False, log=lambda *args: None)
        self.assertEqual(counts[WEIGHTED.name], 3)
        self.assertEqual((counts["within"], counts["witness"], counts["next"]), (1, 1, 2))
