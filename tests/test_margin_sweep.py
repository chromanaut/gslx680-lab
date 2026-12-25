"""Replay the margin boundaries without tuning any touch thresholds."""

import unittest

from lab import margin_sweep as sweep, retap_deficit


class MarginSweepTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.targets = {c[:4]: c for c in sweep.targets()}

    def test_a4_boundary(self):
        single, pair, _ = sweep.TARGETS
        for margin, hits in ((36, (185, 186, 187)), (37, (185,)), (44, ())):
            self.assertEqual(sweep.detected(self.targets[single], margin), hits)
        self.assertEqual(sweep.detected(self.targets[pair], 18), (187,))
        self.assertEqual(sweep.detected(self.targets[pair], 19), ())

    def test_lite_continuation_and_named_controls(self):
        case = self.targets[sweep.TARGETS[-1]]
        self.assertEqual(sweep.detected(case, 0), tuple(range(179, 183)))
        for margin in (1, 18):
            self.assertEqual(sweep.detected(case, margin), tuple(range(179, 184)))
        for margin, rule in ((64, "Neighbor"), (0, "Both")):
            self.assertEqual(retap_deficit.replay(case.rows, margin)[2],
                             retap_deficit.replay(case.rows, rule)[2])
        for invalid in (-1, 65, True):
            with self.assertRaises(ValueError):
                retap_deficit.Correction(invalid)

    def test_historical_early_crossing(self):
        levels = {m: (before, early, late) for m, before, early, late in sweep.historical()}
        self.assertEqual(levels[64], (168, 168, 151))
        self.assertEqual(levels[18], (214, 214, 197))
        self.assertEqual(levels[52][0], 180)
        self.assertEqual(levels[53][0], 179)

    def test_false_contact_after_stable_negative_step(self):
        for neighbor in (116, 180):
            for rule, depth in (("Both", 180), (18, 198), ("Neighbor", 244)):
                self.assertEqual(sweep.negative(rule, depth, neighbor), 12)
                if depth > 180:
                    self.assertEqual(sweep.negative(rule, depth - 1, neighbor), 0)
                self.assertEqual(sweep.negative(rule, depth, neighbor, length=4), 0)
                self.assertEqual(sweep.negative(rule, depth, neighbor, support=False), 0)
        self.assertEqual(sweep.negative("Current", 244, 116), 0)
        self.assertEqual(sweep.negative("Current", 244, 180), 12)
