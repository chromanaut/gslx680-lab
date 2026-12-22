from dataclasses import replace
import unittest

from lab.baseline import starts_from_log
from lab.grid_onsets import Crossing, matched, trials
from lab.grid_recovery import verify
from lab.held import replay
from lab.paths import EXAMPLES


IDLE = EXAMPLES / "grid-onsets-idle-a4.log.gz"
GESTURES = EXAMPLES / "grid-onsets-a4.log.gz"


class GridOnsetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = trials(GESTURES)

    def test_idle(self):
        segments = list(starts_from_log(IDLE, expected="grid-idle"))
        self.assertEqual([len(fs) for _, fs in segments], [32, 1025] * 2)
        for start, frames in segments:
            current, distant = verify(start, frames)
            self.assertEqual(current, distant)
            self.assertFalse(any(current.screen) or any(current.home))

    def test_cues(self):
        cues = []
        replay(GESTURES, cue=cues.append)
        actions = ["Keep holding", "Tap bottom", "Tap bottom", "Keep holding"] * 2
        expected = []
        for n, action in enumerate(actions, 1):
            expected.extend((f"{n}/8 Hold center", action, "Lift"))
            if n <= 6:
                expected.append("Tap center gently")
        self.assertEqual(cues, expected)

    def test_assigned_pairs(self):
        self.assertFalse(any(row.issue for row in self.rows))
        self.assertEqual([row.reports for row in self.rows], [0, 6, 4, 0, 0, 6, 7, 0])
        for i in (0, 2, 4):
            a, b = self.rows[i:i + 2]
            self.assertTrue(matched(a, b))
            self.assertFalse(matched(a, replace(b, returned=0)))
            self.assertFalse(matched(a, replace(b, issue="early lift")))

    def test_measured_taps_and_lift_controls(self):
        self.assertEqual([row.reference for row in self.rows], [198, 282, 213, 280, 376, 369, 0, 0])
        self.assertEqual([len(row.levels) for row in self.rows], [1, 4, 3, 5, 6, 4, 0, 0])
        for row, scans in zip(self.rows, (0, 3, 0, 2, 5, 0, 0, 0), strict=True):
            self.assertEqual([s.scans for s in row.scores[:6]], [scans] * 6)
            self.assertFalse(any(s.early or s.late or s.split for s in row.scores))

    def test_first_proposal_already_crossed(self):
        self.assertEqual([n for n, r in enumerate(self.rows, 1) if r.crossing], [6])
        row = self.rows[5]
        self.assertEqual(row.crossing, Crossing(605, -41, 202, 241, (82, 75, 28)))
        self.assertEqual(row.levels, (31, 78, 93, 77))
        self.assertEqual([s.scans for s in row.scores[-2:]], [4, 3])
        self.assertTrue(row.scores[-1].short)
