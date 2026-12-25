"""Coverage, timing and negative controls for experiment 152."""

import unittest

from lab import drop_coverage as drops
from lab.distant_probe import grid


def row(channel=62, depth=180):
    values = list(grid())
    values[channel] = -depth
    return tuple(values)


class DropCoverageTests(unittest.TestCase):
    def test_five_scans_must_share_a_cell_and_be_clear(self):
        data = [row()] * 4 + [row(67)] * 4
        self.assertEqual(drops.profile(data, [True] * 8), (180, 0, 4, 0))
        clear = [True] * 4 + [False] + [True] * 4
        self.assertEqual(drops.profile([row()] * 9, clear), (180, 0, 4, 0))

    def test_spatial_extent_uses_physical_neighbors_and_excludes_home(self):
        values = list(row())
        values[52], values[67] = -64, -63
        values[0], values[140] = -100, -550
        self.assertEqual(drops.profile([values] * 5, [True] * 5), (180, 180, 5, 2))

    def test_sustained_depth_is_an_upper_bound_on_stable_depth(self):
        data = [grid(62, 67)] * 4 + [tuple(-180 if i in (62, 67) else 0 for i in range(141))]
        self.assertEqual(drops.profile(data, [True] * 5), (384, 180, 5, 2))
        self.assertFalse(drops.check(data, [True] * 5, 18).corrected)

    def test_constructed_return_qualifies_only_after_interruption_with_weak_neighbor(self):
        data = drops.burst([grid()] * 21, 1)
        data[0] = grid()
        clear = [True] * 21
        self.assertEqual(drops.profile(data, clear), (280, 280, 8, 4))
        self.assertFalse(drops.check(data, clear, 18).corrected)
        self.assertFalse(drops.check(data, clear, "Current", interrupt=True).corrected)
        self.assertEqual(drops.check(data, clear, 18, interrupt=True),
                         drops.Result(True, True, 15, 262, 12, 12))
        self.assertEqual(data[0], grid())

    def test_interruption_preserves_deadline_and_first_use(self):
        for length in (4, 5):
            rows = [grid()] * (1024 - length) + [grid(62, 67)] * (length + 1)
            result = drops.check(rows, [True] * len(rows), 18, interrupt=True)
            self.assertEqual(result.corrected, length == 5)
            self.assertEqual(result.quiet, int(length == 5))

    def test_lite_drop_with_untouched_baseline(self):
        start, frames = list(drops.starts("secondary-pairs-a4lite"))[5]
        rows = [drops.reference_values(start, f) for f in frames[:1024]]
        clear = [max(f.peak, f.bezel) < 180 for f in frames[:1024]]
        self.assertEqual(drops.profile(rows, clear).sustained, 103)
        self.assertEqual(max(r[61] for r in rows[1014:1019]), -103)

    def test_recorded_idle_and_held_start(self):
        for kind, name, n, frames, start in drops.recordings("a4"):
            if kind == "reference":
                self.assertEqual(len(frames), 32)
                continue
            clear = [max(f.peak, f.bezel) < 180 for f in frames]
            rows = [f.samples for f in frames]
            if kind == "idle":
                self.assertEqual(len(rows), 1025)
                self.assertLess(drops.profile(rows[:1024], clear[:1024]).sustained, 5)
                self.assertEqual(drops.check(rows, clear, 18, interrupt=True),
                                 drops.Result(True, False, 0, None, 0, 0))
            elif (name, n) == ("grid-onsets", 3):
                self.assertEqual(drops.profile(rows[:1024], clear[:1024]), (308, 304, 435, 3))
                rebased = [tuple(drops.reference_values(start, f)) for f in frames]
                self.assertFalse(drops.check(rebased, clear, 18).corrected)
                self.assertFalse(drops.check(rows, clear, "Current").corrected)
                self.assertEqual(drops.check(rows, clear, 18),
                                 drops.Result(True, True, 655, 140, 0, 0))
                return
        self.fail("missing marked A4 round 3")
