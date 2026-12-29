"""Experiment 188. Check the report stream as well as the aligned scoring windows."""

import unittest

from lab import reader_comparison
from lab.confirmed_retry import Confirmed
from lab.coordinates import GRID
from lab.distant_probe import grid
from lab.margin_probe import predictions
from lab.swipe_continuation import project
from lab.swipe_return import Rule, injected, recorded


def point(index, strength=240):
    row = list(grid())
    row[GRID[index]] = strength
    row[GRID[index + 1]] = 64
    return tuple(row)


def stream(rows):
    before = predictions(rows, model=Confirmed())
    return list(project(rows, before, "Motion", accept=Rule("test", check=True, rise=90).accept))


class ReturnTests(unittest.TestCase):
    def test_buffer_delivers_one_scan_tap_after_lift(self):
        out = stream([point(12), point(22, 150), point(72), grid(), grid(), grid()])
        self.assertEqual([bool(o.report[0]) for o in out], [False, True, False, True, False, False])
        self.assertEqual([o.pulse for o in out], [False, True, True, True, True, False])
        self.assertEqual(len(list(reader_comparison.contacts(out))), 2)
        # A reader that misses this single clear sees just one continuous ID.
        self.assertEqual(len(list(reader_comparison.contacts(out[:2] + out[3:]))), 1)

    def test_return_at_pitch_and_rise_boundaries(self):
        for level, kept in ((240, True), (241, False)):
            out = stream([point(12), point(22, 150), point(32, level), grid(), grid(), grid()])
            self.assertEqual(out[2].bridged, kept)
            self.assertTrue(out[3].report[0])
        out = stream([point(12), point(22, 150), point(42, 180), grid(), grid(), grid()])
        self.assertFalse(out[2].report[0])

    def test_rejected_return_starts_fresh_motion_history(self):
        out = stream([point(12), point(22, 150), point(32, 241), point(32, 150), grid(), grid()])
        self.assertFalse(out[2].report[0])
        self.assertFalse(out[4].report[0])

    def test_no_synthetic_lift_before_pair_home_or_cancel(self):
        for cells in ((GRID[12], GRID[18]), (140,), (GRID[12], GRID[15], GRID[18])):
            rows = [point(12), point(22, 150), grid(contact=cells), grid(), grid(), grid()]
            before = list(predictions(rows, model=Confirmed()))
            out = stream(rows)
            self.assertTrue(out[2].bridged)
            self.assertEqual(out[3].report, before[2].report)

    def test_recorded_and_constructed_cases(self):
        live, levels = recorded()
        self.assertEqual(levels, [510, 677, 708, 238])
        taps = injected(levels)
        for name, counts in live.items():
            with self.subTest(rule=name):
                self.assertEqual((counts["lite"], counts["changed"]), (19, 0))
                self.assertEqual((counts["retaps"], counts["bounce"]), (4, 2))
        self.assertEqual([live[f"cap-{n}"]["missing"] for n in (1, 2, 4, 6, 8)], [13, 9, 5, 2, 0])
        self.assertEqual([taps[f"cap-{n}"]["near"] for n in (1, 2, 4, 6, 8)], [4, 7, 13, 18, 18])
        self.assertEqual((taps["Motion"]["near"], taps["Motion"]["corner"]), (18, 18))
        for name, missing, near, weak in (("distance", 0, 18, 18), ("rise-64", 4, 0, 2),
                                          ("rise-90", 0, 0, 12), ("rise-128", 0, 2, 17),
                                          ("rise-180", 0, 16, 18)):
            with self.subTest(rule=name):
                self.assertEqual(live[name]["missing"], missing)
                self.assertEqual(taps[name]["corner"], 0)
                self.assertEqual((taps[name]["near"], taps[name][238]), (near, weak))
