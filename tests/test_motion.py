from collections import Counter
import unittest

from lab.coordinates import GRID, PITCH, centroid
from lab.local_noise import correct, samples, signal
from lab.motion import MODELS, PATHS, anchor, blend, estimates, gaussian, recording, score, simulate
from lab.peaks import screen


class MotionTests(unittest.TestCase):
    def test_same_detector_and_guard_against_shared_neighbor(self):
        d = [0] * 141
        left, middle, right = GRID[60:63]
        d[left], d[middle], d[right] = 310, 300, 320
        d[140] = 900
        points = estimates(d)
        self.assertEqual(points["raw"], screen(d)[1])
        self.assertEqual(points["quiet"], screen(d, weights=correct(d, "quiet"))[1])
        self.assertEqual(len(points["raw"]), 2)
        self.assertEqual(points["blend"], points["quiet"])
        # The middle window would include both peaks.
        self.assertNotEqual(centroid(d, middle), points["blend"][0])
        self.assertEqual(blend(d, [0] * 141, [right, left], left), centroid(d, left))

    def test_lite_reversal_and_planted_finger(self):
        rows = samples("motion-touch")
        self.assertEqual(len(rows), 745)
        frames = recording(rows)
        self.assertEqual(Counter(len(f["raw"]) for f in frames), {0: 355, 1: 110, 2: 280})
        for row, frame in zip(rows, frames):
            self.assertEqual(row[4], frame["raw"][0] if frame["raw"] else None)
            self.assertEqual({len(p) for p in frame.values()}, {len(frame["raw"])})
        for model in MODELS:
            xs = [f[model][0][0] for r, f in zip(rows, frames) if r[0] < 16 and f[model]]
            self.assertGreater(max(xs) - max(xs[0], xs[-1]), 4 * PITCH)
        self.assertEqual(anchor(frames, "raw")[0], 280)
        self.assertGreater(anchor(frames, "raw")[2], 11)
        self.assertLess(anchor(frames, "blend")[2], 3)

    def test_anchor_rejects_interrupted_gesture(self):
        pair = {"raw": [(100, 100), (400, 100)]}
        with self.assertRaises(ValueError):
            anchor([pair, {"raw": []}, pair], "raw")

    def test_noise_and_center_error_are_different(self):
        # No added noise. Clipping a footprint at the edge can still bias the centroid.
        rows = [(0, [0] * 141), (1, [0] * 141)]
        run = simulate(rows, lambda u: [(0, 6, 500)], gaussian)
        n, missed, scores = score([run])
        self.assertEqual((n, missed), (2, 0))
        for position, noise, worst in scores.values():
            self.assertGreater(position, 0)
            self.assertEqual((noise, worst), (0, 0))

    def test_simulated_pinch(self):
        rows = samples("motion-idle")
        self.assertTrue(all(row[4] is None for row in rows))
        n, missed, scores = score([simulate(rows, PATHS["pinch"], signal)])
        self.assertEqual((n, missed), (165, 0))
        self.assertGreater(scores["quiet"][2], 30)
        self.assertLess(scores["blend"][2], 3)

    def test_count_mismatches_are_separate(self):
        truth = [(10, 10)]
        clean = {m: truth for m in MODELS}
        missing = {m: [] for m in MODELS}
        n, missed, scores = score([[(truth, clean, missing), (truth, clean, clean)]])
        self.assertEqual((n, missed), (2, 1))
        self.assertEqual(scores["raw"], (0, 0, 0))
