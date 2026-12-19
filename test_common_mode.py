from pathlib import Path
import unittest

from common_mode import hold_motion, lag, noise, releases, subtract
from home import Release
from peaks import screen, screen_median
from view import load


EXAMPLES = Path(__file__).with_name("examples")


class CommonModeTests(unittest.TestCase):
    def test_channel_selection_and_rounding(self):
        d = [-4] * 70 + [-1] * 70 + [900]
        self.assertEqual(screen_median(d), -2.5)
        self.assertEqual(subtract(d), [-2] * 70 + [1] * 70 + [900])
        # If correction removes all local weights, keep the original centroid.
        d = [181] * 141
        self.assertEqual(screen(d, weights=subtract(d)), screen(d))

    def test_lag_uses_scan_numbers(self):
        self.assertEqual(lag({1: 2, 3: 4, 5: 6}, 1), (0, None))
        self.assertEqual(lag({1: 2, 3: 2, 5: 2}, 2), (2, None))

    def test_idle_cycle(self):
        for name, count, half, whole in (("common", 247, 187, 144), ("two-finger", 167, 141, 118)):
            rows = load(EXAMPLES / f"{name}-idle.log.gz")
            scans = {r[1]: screen_median(r[-1]) for r in rows}
            self.assertEqual(len(scans), count)
            for gap, pairs, sign in ((13, half, -1), (26, whole, 1)):
                n, r = lag(scans, gap)
                self.assertEqual(n, pairs)
                self.assertGreater(sign * r, .99)
            raw = [r[-1] for r in rows]
            corrected = list(map(subtract, raw))
            self.assertLess(noise(corrected), noise(raw) / 3)
            self.assertTrue(all(max(d) < 180 for d in raw + corrected))

    def test_light_hold_and_slides(self):
        path = EXAMPLES / "common-touch.log.gz"
        rows = load(path)
        self.assertEqual(len(rows), 867)
        expected = [Release(1436, 1701, False), Release(2152, 2191, True), Release(2537, 2593, True)]
        raw = [r[-1] for r in rows]
        models = (list(map(screen, raw)), [screen(subtract(d)) for d in raw],
                  [screen(d, weights=subtract(d)) for d in raw])
        for model in models:
            self.assertEqual(releases(rows, model), expected)
            self.assertEqual([len(p) for _, p in model], [int(max(d[:140]) >= 180) for d in raw])
        steps, motion = hold_motion(rows, (6, 12), models)
        self.assertEqual(steps, 84)
        self.assertEqual([round(x, 3) for x in motion], [0.957, 0.779, 0.779])

    def test_hold_skips_gaps(self):
        point = (1, [(32, 32)])
        with self.assertRaises(ValueError):
            hold_motion([(0,), (1,), (2,)], (0, 3), [[point, (0, []), point]])

    def test_borderline_onsets(self):
        for name, scan, pairs in (("two-finger-touch", 602, 450), ("controller", 2744, 0)):
            rows = load(EXAMPLES / f"{name}.log.gz")
            changes = []
            preserved = 0
            for row in rows:
                d = row[-1]
                w = subtract(d)
                regions, points = screen(d)
                corrected = screen(w)[1]
                if len(corrected) != len(points):
                    changes.append((row[1], len(points), len(corrected)))
                weighted = screen(d, weights=w)
                self.assertEqual((weighted[0], len(weighted[1])), (regions, len(points)))
                preserved += len(points) == len(corrected) == 2
            self.assertEqual(changes, [(scan, 1, 0)])
            self.assertEqual(preserved, pairs)
