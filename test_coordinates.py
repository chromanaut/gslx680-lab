from math import dist
from pathlib import Path
from statistics import median
import unittest

from coordinates import GRID, position, reference
from view import analyze, load, locate


def replay(name):
    rows = load(Path(__file__).with_name("examples") / f"{name}.log.gz")
    frames, peaks = analyze(rows)
    return frames, peaks, locate(frames)


class CoordinateTests(unittest.TestCase):
    def test_upright_grid(self):
        self.assertEqual(sorted(GRID), list(range(140)))
        for channel, expected in ((130, (32, 32)), (139, (608, 32)), (0, (32, 864)), (9, (608, 864))):
            delta = [0] * 150
            delta[channel] = 180
            self.assertEqual(position(delta), expected)

    def test_local_centroid(self):
        delta = [0] * 150
        delta[130] = 364
        delta[135] = 164  # physical neighbor to the right, one third of the weight
        delta[120] = 64   # at the noise floor
        delta[139] = 301  # far edge must not wrap into the neighborhood
        delta[149] = 900  # unidentified
        self.assertEqual(position(delta), (48, 32))
        delta[140] = 365
        self.assertEqual(position(delta), "bezel")
        self.assertIsNone(position([179] * 141 + [900] * 9))

    def test_reference_exclusions(self):
        self.assertEqual(reference([401, 311, 0, 1]), (311, 495))
        for report in (None, [], [401, 311, 0, 2], [928, 32, 1, 1], [882, 335, 4, 1]):
            self.assertIsNone(reference(report))

    def test_independent_positions(self):
        _, _, idle = replay("independent-idle")
        self.assertTrue(all(pair == (None, None) for pair in idle))
        _, peaks, points = replay("independent-touch")
        self.assertTrue(all(ref is None for _, ref in points))
        self.assertEqual([points[i][0] for i in peaks], [
            (325, 486), (68, 59), (560, 57), (573, 838), (74, 841), (344, 486), "bezel", "bezel",
        ])

    def test_bezel_recording_at_screen_edges(self):
        _, _, points = replay("bezel")
        pairs = [(p, r) for p, r in points if isinstance(p, tuple) and r is not None]
        self.assertEqual(len(pairs), 116)
        outside = sum(not (32 <= x <= 608 and 32 <= y <= 864) for _, (x, y) in pairs)
        self.assertEqual(outside, 115)
        self.assertEqual(round(median(dist(p, r) for p, r in pairs), 1), 26.0)

    def test_paired_recording(self):
        frames, peaks, points = replay("paired")
        self.assertEqual(len(frames), 969)
        self.assertEqual(points[peaks[0]], ((312, 497), (311, 495)))
        # Removing every report must leave the raw estimates unchanged.
        blind = [(*f[:4], None, *f[5:]) for f in frames]
        self.assertEqual(locate(blind), [(point, None) for point, _ in points])

        holds, swipes = [], []
        mismatches = 0
        for frame, (point, ref) in zip(frames, points, strict=True):
            t, contact = frame[0], frame[4]
            if t < 5 or contact is None or (contact and contact[3] != 1):
                continue
            if isinstance(point, tuple) and ref is not None:
                (holds if t < 30 else swipes).append(dist(point, ref))
            elif point is None and not contact:
                continue
            elif point == "bezel" and contact and contact[2] == 1:
                continue
            else:
                mismatches += 1
        self.assertEqual((len(holds), len(swipes), mismatches), (124, 102, 9))
        self.assertEqual(median(holds + swipes), 4)
        self.assertAlmostEqual(median(holds), 2.236, places=3)
        self.assertAlmostEqual(median(swipes), 7.071, places=3)
