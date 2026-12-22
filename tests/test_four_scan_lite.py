import unittest

from lab.four_scan_lite import crop, join, totals, trials
from lab.guarded_retaps import grid_placements


class FourScanLiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = list(trials())

    def group(self, label):
        rows = {(exp, n): (gap, grid, band) for name, exp, n, gap, grid, band in self.rows
                if name == label}
        self.assertEqual(len(rows), 12)
        return rows

    def test_join_preserves_banks_and_release(self):
        for placement, (exp, n, start, frames, _, lift, (begin, end)) in grid_placements():
            if begin == end:
                continue
            short, first, stop = join(start, frames, lift, begin)
            removed = begin - first
            self.assertGreater(removed, 0)
            self.assertEqual(removed % 2, 0)
            self.assertEqual(end - stop, removed)
            self.assertGreaterEqual(first - lift, 4)
            source = frames[:first] + frames[begin:]
            for i, (sample, original) in enumerate(zip(short, source, strict=True)):
                self.assertEqual(sample.scan, frames[0].scan + i)
                self.assertEqual(sample.scan % 2, original.scan % 2)
                self.assertEqual(sample.samples, original.samples)
            band, reduced = crop(placement, short)
            self.assertEqual((band.width, band.channels[-1]), (40, 140))
            self.assertEqual(reduced[first].samples, tuple(frames[begin].samples[c] for c in band.channels))

    def test_recorded_and_hidden_contacts(self):
        recorded = self.group("Recorded")
        self.assertEqual({key for key, (_, grid, _) in recorded.items() if grid.delay is not None},
                         {(96, 1), (96, 6)})
        self.assertEqual({key for key, (_, grid, band) in recorded.items()
                          if grid.delay is None and band.delay is not None},
                         {(90, 2), (90, 3), (90, 6), (94, 2), (94, 3)})
        self.assertEqual(list(totals([grid for _, grid, _ in recorded.values()])), [(3, 5, 4, 48)] * 3)
        self.assertEqual(list(totals([band for _, _, band in recorded.values()])), [(1, 4, 7, 57)] * 3)

    def test_only_one_immediate_opportunity_with_history(self):
        short = self.group("Short")
        self.assertEqual([key for key, (_, grid, _) in short.items() if grid.delay == 0], [(96, 6)])
        gap, grid, band = short[96, 6]
        self.assertEqual((gap, grid.level), (5, 33))
        self.assertEqual(grid.taps, ("......", "xxxxx.", "......"))
        self.assertEqual(grid, band)
        gap, grid, _ = short[96, 1]
        self.assertEqual((gap, grid.delay, grid.taps), (5, 1, ("..xxx.",) * 3))
        self.assertEqual(list(totals([g for _, g, _ in short.values()])),
                         [(4, 5, 3, 40), (3, 6, 3, 45), (4, 5, 3, 40)])

    def test_isolated_onsets(self):
        isolated = self.group("Isolated")
        for gap, grid, band in isolated.values():
            self.assertEqual((gap, grid.delay, band.delay), (4, 0, 0))
            self.assertEqual(grid.taps, band.taps)
        self.assertEqual(list(totals([g for _, g, _ in isolated.values()])),
                         [(4, 5, 3, 40), (0, 5, 7, 65), (4, 5, 3, 41)])
        self.assertEqual([g.level for _, g, _ in isolated.values() if "x" not in g.taps[2]],
                         [17, 59, 68, 33])

    def test_quiet_outside_taps(self):
        for label, exp, n, _, grid, band in self.rows:
            for result in (grid, band):
                self.assertFalse(any(result.early + result.late), (label, exp, n))
                for tap in result.taps:
                    self.assertNotIn(".", tap.strip("."), (label, exp, n))
