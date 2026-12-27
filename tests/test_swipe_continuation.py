"""Experiment 186. Check motion, lift and reader-visible contact boundaries."""

import unittest

from lab import reader_comparison, swipe_continuation as swipe
from lab.baseline import starts
from lab.confirmed_retry import Confirmed
from lab.coordinates import GRID
from lab.distant_probe import grid
from lab.margin_probe import predictions
from lab.swipe_grid import gaps


def sample(index, level=240, neighbor=64):
    row = list(grid())
    row[GRID[index]] = level
    row[GRID[index + 1]] = neighbor
    return tuple(row)


def compare(rows, rule="Motion"):
    original = list(predictions(rows, model=Confirmed()))
    return original, list(swipe.project(rows, original, rule))


class ContinuationTests(unittest.TestCase):
    def test_motion_keeps_the_same_id_and_moves_the_release_pulse(self):
        rows = [sample(12), sample(22, 100), sample(32), grid(), grid()]
        original, out = compare(rows)
        self.assertEqual(len(list(reader_comparison.contacts(original))), 2)
        self.assertEqual(list(reader_comparison.contacts(out)), [
            reader_comparison.Contact(0, 3, "lift", ()),
        ])
        self.assertEqual(out[1].report[0], [(1, (160, 160))])
        self.assertEqual([o.pulse for o in out], [True, True, True, True, False])

    def test_weak_peaks_cannot_start_or_restart_a_gesture(self):
        rows = [sample(12, 179), sample(12), sample(22, 99), sample(32, 170),
                sample(42), grid(), sample(52), grid(), grid()]
        original, out = compare(rows)
        self.assertEqual([o.report for o in out], [o.report for o in original])
        self.assertEqual(len(list(reader_comparison.contacts(out))), 3)

    def test_stationary_isolated_and_distant_signals(self):
        for weak in (sample(12, 150), sample(22, 150, 63), sample(32, 150)):
            with self.subTest(weak=weak):
                _, out = compare([sample(12), weak, grid()])
                self.assertFalse(out[1].report[0])
        _, out = compare([sample(12), sample(22, 150), sample(22, 150), sample(22, 150)])
        self.assertEqual([o.bridged for o in out], [False, True, True, False])

    def test_pair_survivor_and_home_do_not_prime_continuation(self):
        for extra in (grid(contact=(GRID[12], GRID[18])), grid(contact=(140,)),
                      grid(contact=(GRID[12], GRID[15], GRID[18]))):
            rows = [sample(12), extra, sample(12), sample(22, 150), grid(), grid()]
            original, out = compare(rows)
            self.assertEqual([(o.report, o.pulse) for o in out], [(o.report, o.pulse) for o in original])

    def test_swipes(self):
        trials = [(hits, seen, out) for _, rule, hits, seen, out in swipe.swipes() if rule == "Motion"]
        self.assertEqual(len(trials), 12)
        self.assertEqual(sum(bool(gaps(hits)) for hits, _, _ in trials), 5)
        self.assertEqual(sum(len(gaps(seen)) for _, seen, _ in trials), 0)
        self.assertEqual([seen[-1] - hits[-1] for hits, seen, _ in trials],
                         [0, 0, 0, 0, 6, 0, 1, 6, 0, 0, 5, 0])
        for _, seen, out in trials:
            self.assertEqual([i for i, o in enumerate(out) if o.pulse], seen + [seen[-1] + 1])

    def test_recorded_retaps_still_have_clear_scans_in_the_strip(self):
        rows = list(swipe.retaps())
        self.assertEqual(len(rows), 20)
        self.assertEqual(min(clear for _, _, _, clear in rows), 5)
        self.assertEqual(sum(gap != clear for _, _, gap, clear in rows), 5)

    def test_rejects_the_bottom_to_center_jump(self):
        _, frames = list(starts("grid-onsets-a4lite"))[3]
        rows = [f.samples for f in frames]
        original, motion = compare(rows)
        peak = list(swipe.project(rows, original, "Peak"))
        self.assertTrue(any(e.jumps for e in reader_comparison.contacts(peak)))
        self.assertEqual([(o.report, o.pulse) for o in motion], [(o.report, o.pulse) for o in original])
