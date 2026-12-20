from itertools import groupby, pairwise
import unittest

from lab.local_noise import samples
from lab.peaks import screen
from lab.tracking import track


class TrackingTests(unittest.TestCase):
    def test_lift_rejoin_and_clear(self):
        left, right = (85, 450), (570, 440)
        frames = [[right], [left, right], [left], [left], [right, left], [], [right, left]]
        self.assertEqual(list(track(frames)), [[1], [2, 1], [2], [2], [1, 2], [], [2, 1]])

    def test_match_the_whole_pair(self):
        # Both current positions are closer to the old right finger.
        # Greedily matching the strongest first would give it the wrong ID.
        frames = [[(100, 300), (300, 300)], [(210, 300), (400, 300)]]
        self.assertEqual(list(track(frames)), [[1, 2], [1, 2]])

    def test_equal_costs_and_extra_peaks_reset_tracking(self):
        left, right, center = (100, 300), (500, 300), (300, 300)
        pair = [left, right]
        for unresolved in ([center], [(300, 100), (300, 500)], [left, left], [*pair, center]):
            self.assertEqual(list(track([pair, unresolved, [right]])), [[1, 2], None, [1]])
        self.assertEqual(list(track([[center], pair])), [[1], None])

    def test_rotation_does_not_sort_by_horizontal_position(self):
        frames = [[(100, 300), (500, 300)], [(200, 200), (400, 400)],
                  [(300, 150), (300, 450)], [(400, 200), (200, 400)]]
        self.assertEqual(list(track(frames)), [[1, 2]] * len(frames))

    def test_recorded_intervals(self):
        # In these noncrossing gestures the first finger stays on the left
        # (axis 0) or above the other (axis 1). Only the check uses the axis.
        for name, axes, expected, singles in [
            ("two-finger-touch", [0, 1, 1, 0], [(59, 0), (80, 0), (51, 3), (260, 3)], [1, 2, 1, 1, 1]),
            ("local-touch", [0], [(161, 0)], [1, 1, 1]),
            ("motion-touch", [0], [(280, 24)], [1, 1]),
            ("peaks-touch", [0], [(366, 12)], [1, 1, 1]),
        ]:
            frames = [screen(r[-1])[1] for r in samples(name)]
            intervals, solo = [], []
            for n, group in groupby(zip(frames, track(frames), strict=True), lambda row: len(row[0])):
                if n == 2:
                    axis = axes[len(intervals)]
                    strongest = []
                    for points, ids in group:
                        first = points[0][axis] < points[1][axis]
                        self.assertEqual(ids, [1, 2] if first else [2, 1], name)
                        strongest.append(first)
                    intervals.append((len(strongest), sum(a != b for a, b in pairwise(strongest))))
                elif n == 1:
                    ids = {slot for _, labels in group for slot in labels}
                    self.assertEqual(len(ids), 1)
                    solo.append(ids.pop())
                else:
                    self.assertEqual(n, 0)
                    self.assertTrue(all(ids == [] for _, ids in group))
            self.assertEqual(intervals, expected, name)
            self.assertEqual(solo, singles, name)
