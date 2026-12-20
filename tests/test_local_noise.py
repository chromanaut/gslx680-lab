from collections import Counter
import unittest

from lab.common_mode import noise
from lab.coordinates import GRID
from lab.local_noise import METHODS, correct, errors, inject, motion, replay, samples, signal
from lab.peaks import local_peaks, quiet_offsets, screen


class LocalNoiseTests(unittest.TestCase):
    def test_alternating_columns_and_fallback(self):
        d = [3] * 140 + [900]
        d[:10] = [-2, 0, 200, 300, 400, 6, 200, 300, 400, 500]
        # Two quiet channels give -1. One quiet channel requires the screen median.
        self.assertEqual(quiet_offsets(d), [-1] + [3] * 27)
        w = correct(d, "quiet")
        self.assertEqual([w[i] for i in GRID[-10:]], [-1, 3, 1, 197, 201, 297, 301, 397, 401, 497])
        for method in METHODS:
            self.assertEqual(correct(d, method)[140], 900)
        self.assertEqual(d[0], -2)

    def test_ranked_offsets(self):
        d = [-7, 0, 5, 3, 201, -8, -5, -1, 0, 500] + [0] * 131
        self.assertEqual(correct(d, "positive")[:10], [-7, 0, 4, 2, 200, -8, -5, -1, 0, 500])
        self.assertEqual(correct(d, "signed")[:10], [-9, -2, 3, 1, 199, -5, -2, 2, 3, 503])

    def test_idle_residuals(self):
        for name, count in (("common-idle", 247), ("two-finger-idle", 167), ("local-idle", 198)):
            rows = samples(name)
            self.assertEqual(len(rows), count)
            self.assertTrue(all(r[4] is None for r in rows))
            corrected = [correct(r[-1], "quiet") for r in rows]
            self.assertLess(noise(corrected), 1)
            self.assertLessEqual(max(abs(v) for g in corrected for v in g[:140]), 6)

    def test_pair_order_and_missing_frames(self):
        pair = [(5, 7), (60, 70)]
        self.assertEqual(errors(pair, pair[::-1]), [0, 0])
        with self.assertRaises(ValueError):
            motion([(1,), (2,), (3,)], [(2, pair), (0, []), (2, pair)], 1, 4, 2)

    def test_lite_holds_and_lift(self):
        rows = samples("local-touch")
        self.assertEqual(Counter(len(local_peaks(r[-1])) for r in rows), {0: 359, 1: 226, 2: 161})
        holds = [(7, 11, 1), (20, 24, 1), (35, 41, 2)]
        results = {m: (changed, steps) for m, changed, _, steps in replay(rows, holds)}
        self.assertEqual(results["quiet"][0], [])
        self.assertEqual(results["signed"][0], [2395])
        for raw, quiet in zip(results["raw"][1], results["quiet"][1]):
            self.assertLess(quiet, raw)
        d = next(r[-1] for r in rows if r[1] == 2395)
        w = correct(d, "signed")
        self.assertEqual((d[77], w[77]), (205, 166))
        self.assertEqual(len(screen(d, weights=w)[1]), 2)

    def test_threshold_and_home(self):
        for name, expected in (("common-touch", [2587]), ("controller", [2744, 3486]),
                               ("two-finger-touch", [602])):
            for method, changed, same, _ in replay(samples(name), []):
                self.assertTrue(same)
                if method == "quiet":
                    self.assertEqual(changed, expected)

    def test_fixed_pair(self):
        clean = signal([(3.2, 6.3, 600), (6.2, 6.3, 530)])
        self.assertEqual(len(local_peaks(clean)), 2)
        idle = [r[-1] for r in samples("local-idle")]
        missed, rms = inject(clean, idle)
        self.assertEqual(missed, 0)
        self.assertLess(rms["quiet"], rms["raw"])
        self.assertGreater(rms["signed"], rms["raw"])
