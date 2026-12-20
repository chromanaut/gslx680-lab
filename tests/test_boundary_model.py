import unittest

from lab import baseline, boundary_model as model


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
