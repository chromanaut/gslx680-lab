import gzip
from pathlib import Path
from statistics import median
import unittest

import budget
from coordinates import GRID
from local_noise import correct
from peaks import NEIGHBORS, local_peaks

EXAMPLES = Path(__file__).with_name("examples")


class BudgetTests(unittest.TestCase):
    def test_workload(self):
        delta = budget.fixture()
        peaks = local_peaks(delta)
        weights = correct(delta, "quiet")
        self.assertEqual(peaks, [GRID[95], GRID[33]])
        for peak in peaks:
            eligible = {j for j in (peak, *NEIGHBORS[peak]) if weights[j] > weights[peak] - 64}
            start = GRID.index(peak)
            self.assertEqual(eligible, {GRID[start + n] for n in (0, 1, 10, 11)})
        self.assertEqual(budget.expected()[1:], ((6, 0x172467a3), (0x0178027c, 0x00fd00f7),
                                                (0x017c027f, 0x00ff00fb), (0, 0)))

    def test_measured_intervals(self):
        for model in ("a4", "lite", "a4-repeat", "lite-repeat"):
            polls = budget.load(EXAMPLES / f"budget-{model}.log.gz")
            self.assertEqual([len(polls[name]) for name in budget.PHASES], [32, 32, 32, 32, 16])
            self.assertEqual(median(polls["empty"]), 18644)
            self.assertEqual(median(polls["blend"]), 16980)
            for slower, faster in zip(budget.PHASES[1:4], budget.PHASES[:3]):
                self.assertLess(max(polls[slower]), min(polls[faster]))

    def test_rejects_partial_stale_and_corrupt_logs(self):
        with gzip.open(EXAMPLES / "budget-lite.log.gz", "rt") as f:
            lines = f.read().splitlines()
        for bad in (lines[:-1], lines + lines[-1:], lines[1:] + lines[:1],
                    [", 72 0 00000000 00000000", *lines[1:]],
                    [", 72 65536 00000000 00000000", *lines[1:]],
                    [lines[0], lines[1][:-1] + "4", *lines[2:]],
                    [*lines[:3], lines[3][:-1] + "0", *lines[4:]]):
            with self.assertRaises(ValueError):
                budget.parse(bad)
