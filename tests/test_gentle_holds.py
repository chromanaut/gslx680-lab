"""Experiment 139. Distinguish missed holds from premature releases."""

import unittest

from lab.gentle_center import step
from lab.gentle_holds import Coverage, attenuate, coverage, simulate, transfers
from lab.live_pairs import RETURN
from lab.single_recovery import Single


class GentleHoldTests(unittest.TestCase):
    def test_coverage(self):
        peaks = [0, 180, 200, 250, 240, 220, 170]
        self.assertEqual(coverage(peaks, [0, 0, 1, 0, 1, 0, 0]), Coverage(5, 2, 1, 1, 1))
        self.assertEqual(coverage(peaks, [0] * 7), Coverage(5, 0, None, 0, None))
        for reports in ([1, 0, 0, 0, 0, 0, 0], [0, 1, 2, 1, 1, 1, 0], [0] * 6):
            with self.assertRaises(ValueError):
                coverage(peaks, reports)
        with self.assertRaises(ValueError):
            coverage([180, 0, 180], [1, 0, 1])

    def test_attenuation(self):
        row = [20] * 138 + [-12, 420, 500]
        self.assertEqual(attenuate(row, 4), row)
        self.assertEqual(attenuate(row, 3), [20] * 138 + [-12, 320, 500])
        self.assertEqual(attenuate(row, 2), [20] * 138 + [-12, 220, 500])

    def test_two_holds_across_four_startups(self):
        cases = {key: (peak, result) for key, peak, result in simulate()}
        self.assertEqual(len(cases), 24)
        for n in range(1, 5):
            lag = int(n == 3)
            self.assertEqual(cases[1, 4, n], (588, Coverage(223, 223 - lag, lag, 0, 0)))
            self.assertEqual(cases[1, 2, n], (296, Coverage(222, 0, None, 0, None)))
            for quarters, peak in ((4, 728), (3, 549), (2, 370)):
                self.assertEqual(cases[2, quarters, n], (peak, Coverage(227, 227, 0, 0, 0)))
        self.assertEqual(cases[1, 3, 1], (442, Coverage(223, 4, 2, 0, 217)))
        self.assertEqual(cases[1, 3, 2], (442, Coverage(223, 2, 71, 0, 150)))
        for n in (3, 4):
            self.assertEqual(cases[1, 3, n], (442, Coverage(223, 222, 1, 0, 0)))

    def test_first_early_release(self):
        _, rows, peaks = next(t for t in transfers() if t[0] == (1, 3, 1))
        model = Single(tuple(range(141)), 16)
        decisions = {}
        for scan, row in enumerate(rows, 17):
            decisions[scan] = step(model, scan, row)
            if scan == 538:
                self.assertEqual(model.reference.anchor, row[:140])
        self.assertEqual([decisions[i][0] for i in range(532, 540)],
                         ["below", "independent"] + ["accepted"] * 4 + ["independent", "cluster"])
        self.assertEqual(peaks[538 - 17 - RETURN], 341)
        self.assertEqual(decisions[538], ("independent", 294, (151, 174, 85, 81, 22)))
        self.assertEqual(decisions[539], ("cluster", 331, (33, 32, 18, 11, 11)))
