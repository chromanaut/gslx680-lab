from collections import Counter
from itertools import groupby
from math import dist
from pathlib import Path
import unittest

from coordinates import GRID
from peaks import local_peaks, screen
from view import analyze, load


EXAMPLES = Path(__file__).with_name("examples")


class PeakTests(unittest.TestCase):
    def test_physical_neighbors_and_bezel(self):
        delta = [0] * 141
        delta[140] = 1000
        self.assertEqual(screen(delta), (0, []))
        # Physical neighbors include diagonals but never wrap across a row.
        delta[GRID[9]] = delta[GRID[10]] = 180
        self.assertEqual(screen(delta), (2, [(32, 96), (608, 32)]))
        delta[GRID[21]] = 181
        self.assertEqual(local_peaks(delta), [GRID[21], GRID[9]])

    def test_plateau_and_saddle(self):
        delta = [0] * 141
        # Raw channels 0, 5, 1 are in physical order on the bottom row.
        delta[0] = delta[5] = delta[1] = 500
        self.assertEqual(local_peaks(delta), [0])
        delta[1] = 501
        self.assertEqual(local_peaks(delta), [1])
        delta[5] = 200
        self.assertEqual(local_peaks(delta), [1, 0])
        self.assertEqual(screen(delta)[0], 1)
        delta[5] = 179
        self.assertEqual(screen(delta)[0], 2)

    def test_idle(self):
        rows = load(EXAMPLES / "two-finger-idle.log.gz")
        self.assertEqual(len(rows), 167)
        self.assertEqual(max(max(r[-1]) for r in rows), 23)
        self.assertTrue(all(screen(r[-1]) == (0, []) for r in rows))

    def test_earlier_single_finger_runs(self):
        for name in ("controller", "independent-touch", "paired", "sweeps", "bezel"):
            frames, _ = analyze(load(EXAMPLES / f"{name}.log.gz"))
            active = [f for f in frames if f[6] == "C" or f[0] >= 5]
            self.assertEqual(max(len(local_peaks(f[-1])) for f in active), 1, name)

    def test_lite_two_fingers(self):
        rows = load(EXAMPLES / "two-finger-touch.log.gz")
        estimates = [screen(r[-1]) for r in rows]
        self.assertEqual(Counter((n, len(p)) for n, p in estimates),
                         {(0, 0): 490, (1, 1): 224, (2, 2): 375, (1, 2): 75})
        for row, (_, points) in zip(rows, estimates, strict=True):
            self.assertEqual(row[4], points[0] if points else None)
        pairs = [list(g) for n, g in groupby(estimates, lambda e: len(e[1])) if n == 2]
        self.assertEqual([len(g) for g in pairs], [59, 80, 51, 260])
        self.assertEqual([sum(regions == 1 for regions, _ in g) for g in pairs], [0, 0, 0, 75])
        closest = min((dist(*points), row[1], points)
                      for row, (_, points) in zip(rows, estimates) if len(points) == 2)
        self.assertEqual(closest[1:], (3188, [(277, 477), (406, 455)]))
