import unittest

from lab import baseline, boundary_model as model
from lab.coordinates import THRESHOLD


class BoundaryModelTests(unittest.TestCase):
    def test_alternating_banks(self):
        rows = [(0,) * 21] * 96
        for n, expected in ((8, [192, 165]), (16, [206, 192]), (32, [213, 206])):
            values = model.residuals(rows, n, -3, 220, 220)
            self.assertEqual(values[0], expected[0])
            self.assertEqual(values[16:20], expected * 2)
            self.assertEqual(model.responses(values), (1, 2 if n == 8 else 1))

    def test_final_calibration_scan_and_first_report(self):
        rows = [(0,) * 21] * 96
        for offset in model.OFFSETS:
            values = model.residuals(rows, 8, offset, 400, 400)
            self.assertEqual(len(values), model.REPORTS)
            self.assertEqual(model.responses(values), (int(offset > -4), 1))
            self.assertEqual(sum(x >= 180 for x in values[:16]), min(4, 4 + offset))
        self.assertEqual(model.responses(model.residuals(rows, 8, -4, 400, 220)), (0, 0))
        with self.assertRaises(ValueError):
            model.residuals(rows[:87], 32, 0, 400, 220)

    def test_same_idle_samples_and_bank_bias(self):
        rows = [[0] * 21 for _ in range(96)]
        for i, row in enumerate(rows):
            row[7] = (100 if i % 2 else -100) + (5 if i == 72 else 0)
        for n in (8, 16, 32):
            values = model.residuals(rows, n, 0, 220, 220)
            self.assertEqual(values[:5], [225, 220, 220, 220, 0])

    def test_paired_cutoff_and_banks(self):
        # Preserve both readings at 64. Reject the high one at 65 in either order.
        rows = [(64, 65, 0, 220)] + [(0, 0, 0, 220)] * 3
        rows += [(0, 0, 65, 220)] + [(0, 0, 0, 220)] * 3
        self.assertEqual(baseline.paired_mean(rows), (8, 0, 0, 220))
        banks = [(100,), (300,)] * 10
        self.assertEqual(list(baseline.replay(banks, 8, estimate=baseline.paired_mean)), [(0,)] * 4)
        for n, refine in ((0, False), (32, False), (8, True)):
            with self.assertRaises(ValueError):
                list(baseline.replay(banks, n, estimate=baseline.paired_mean, refine=refine))

    def test_paired_limits(self):
        # A single burst up to eight scans cannot affect both halves of a pair.
        for width in range(1, 9):
            for start in range(17 - width):
                seed = [(400 if start <= i < start + width else 0,) for i in range(16)]
                self.assertEqual(list(baseline.replay(seed + [(220,)] * 4, 8, estimate=baseline.paired_mean)), [(220,)] * 4)
        # Nine scans can. A large downward glitch is also weighted twice.
        seed = [(0,)] * 7 + [(220,)] * 9
        self.assertEqual(list(baseline.replay(seed + [(220,)] * 4, 8, estimate=baseline.paired_mean)), [(220,), (165,)] * 2)
        seed = [(-800,)] + [(0,)] * 15
        self.assertEqual(list(baseline.replay(seed + [(0,)] * 2, 8, estimate=baseline.paired_mean)), [(200,), (0,)])

    def test_paired_recorded_noise(self):
        for name in ("combined-idle", "lite-combined-idle"):
            for rows in baseline.idle_trials(name):
                for end in range(88, 97):
                    for first, again in model.STRENGTHS:
                        for offset in model.OFFSETS:
                            values = model.residuals(rows[:end], 8, offset, first, again, estimate=baseline.paired_mean)
                            self.assertEqual(model.responses(values), (int(offset > -4), 1))
                            self.assertTrue(all(v >= THRESHOLD for v in values[model.REPEAT:model.REPEAT + 4]))

    def test_second_lowest_rejects_one_low_and_six_highs_per_bank(self):
        rows = [(-800, 220), (7, 220)] + [(400, 220)] * 6
        for i in range(8):
            self.assertEqual(baseline.second_lowest(rows[i:] + rows[:i]), (7, 220))
        with self.assertRaises(ValueError):
            baseline.second_lowest(rows[1:])
        for name, peak in (("combined-idle", 35), ("lite-combined-idle", 41)):
            traces = baseline.idle_trials(name)
            observed = max(abs(v) for rows in traces
                           for delta in baseline.replay(rows, 8, estimate=baseline.second_lowest) for v in delta)
            self.assertEqual(observed, peak)

    def test_sustained_at_thirteen_scans(self):
        rows = [(0,) * 21] * 96
        values = model.residuals(rows, 8, -13, 400, 220, estimate=baseline.second_lowest, sustained=True)
        self.assertEqual(values[:4], [400, 0] * 2)
        self.assertEqual(values[16:20], [220, -180] * 2)
        self.assertEqual(model.responses(values), (2, 2))
        with self.assertRaises(ValueError):
            model.residuals(rows, 8, -17, 400, 220, sustained=True)

    def test_sustained_with_recorded_noise(self):
        for name in ("combined-idle", "lite-combined-idle"):
            results = dict(model.overlap_results(baseline.idle_trials(name)))
            self.assertEqual(len(results), 102)
            for (method, strength, overlap), (first, again) in results.items():
                self.assertEqual((sum(first.values()), sum(again.values())), (270, 270))
                if method == "second_lowest":
                    outcome = "full" if overlap <= 12 else "split" if overlap == 13 else "miss"
                    self.assertEqual((first, again), ({outcome: 270}, {outcome: 270}))
                if method == "paired_mean" and overlap <= 8:
                    self.assertEqual((first, again), ({"full": 270}, {"full": 270}))
            self.assertEqual(results["paired_mean", 400, 9][1], {"split": 270})
            self.assertEqual(results["paired_mean", 400, 10][1], {"miss": 270})
            self.assertGreater(results["bank_mean", 400, 3][1]["short"], 0)

    def test_recorded_noise(self):
        for name, minimum in (("combined-idle", 17), ("lite-combined-idle", 16)):
            results = dict(model.compare(baseline.idle_trials(name)))
            self.assertEqual(len(results), 54)
            for (first, again, n, offset), windows in results.items():
                self.assertEqual(len(windows), 9)
                for a, b in windows:
                    self.assertEqual(sum(a.values()), 30)
                    self.assertEqual(sum(b.values()), 30)
                    if offset >= 0 or again == 400:
                        self.assertEqual(a, {int(offset > -4): 30})
                        self.assertEqual(b, {1: 30})
            splits = [b[2] for a, b in results[220, 220, 8, -3]]
            self.assertEqual((min(splits), max(splits), splits[-1]), (minimum, 30, 26))
            self.assertTrue(all(b == {1: 30} for a, b in results[220, 220, 32, -3]))
            self.assertTrue(all(b == {0: 30} for a, b in results[400, 220, 8, -4]))
