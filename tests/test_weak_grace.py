"""Experiment 171. Two weak scans save a reference but never publish a point."""

import unittest
from itertools import islice

from lab import confirmed_retry, neighbor_baseline, neighbor_gates, rebound_sequence, weak_grace
from lab.baseline import starts
from lab.rebound_shape import DEPTHS, rebound
from lab.short_taps import score


FLAT = [(0,) * 141] * 21


def trial(pulse, window=FLAT):
    return rebound(window, DEPTHS[1], "two-step", pulse)


class WeakGraceTests(unittest.TestCase):
    def test_lite_tap_reports_only_after_full_support(self):
        runs = list(starts("retry-lifts-a4lite"))[1::2]
        _, frames = runs[1]
        rows = [f.samples for f in frames]
        before = list(confirmed_retry.predictions(rows))
        after = weak_grace.replay(rows)
        left, right, a, b = neighbor_gates.tap(frames, "retry-lifts", 2)
        self.assertEqual(score(after[left:right], a, b), (1, 1, 0, 0, 3, -3))
        self.assertEqual(neighbor_gates.compare(frames, before, after),
                         {"changed": 2, "pulse_diff": 2, "added": 1})
        self.assertEqual([o.pulse for o in after[552 - 17:558 - 17]],
                         [False, False, False, True, True, False])
        self.assertEqual(after[555 - 17].report[0], [(1, (298, 433))])
        rows = [f.samples for f in runs[3][1]]
        self.assertEqual(weak_grace.replay(rows), list(confirmed_retry.predictions(rows)))

    def test_one_opportunity_and_strict_limit(self):
        for pulse, expected in (
            ((0, 20, 20), set()), ((0, 19, 20, 24), set()), ((0, 20, 19, 24), set()),
            ((0, 20, 20, 23), set()), ((0, 20, 20, 24), {3}),
            ((0, 20, 20, 24, 24, 24), {3, 4, 5}), ((0, 20, 20, 20, 24), set()),
            ((0, 24), {1}), ((0, 20, 24), {2}),
        ):
            with self.subTest(pulse=pulse):
                self.assertEqual(rebound_sequence.presses(weak_grace.replay(trial(pulse))), expected)

    def test_only_the_same_supported_peak_and_neighbor_can_use_grace(self):
        for change in (
            {67: 60},                 # new leader sharing the same neighbor
            {52: 0, 66: 24},         # a different uncorrected neighbor
            {72: -190},              # third neighbor rise below 32
            {140: 300}, {139: 300},  # Home or an ordinary raw touch
        ):
            rows = trial((0, 20, 20, 24, 24))
            row = list(rows[12])
            for c, value in change.items():
                row[c] = value
            rows[12] = tuple(row)
            with self.subTest(change=change):
                self.assertEqual(weak_grace.replay(rows), list(confirmed_retry.predictions(rows)))

    def test_recorded_noise_can_reach_24_before_delayed_pulse(self):
        window = next(islice(neighbor_baseline.windows("a4"), 21, None))
        rows = trial((0, 20, 20, 20, 24), window)
        model = weak_grace.Grace()
        used = []
        for scan, row in enumerate(rows, 17):
            saved = model.saved
            model.report(scan, row)
            if model.used:
                anchor, common = saved
                self.assertEqual(common, {(62, 52)})
                used.append((scan, weak_grace.rises(range(140), row[:140], anchor)[52]))
        self.assertEqual(used, [(29, 24)])
        self.assertFalse(rebound_sequence.presses(list(confirmed_retry.predictions(rows))))

    def test_original_snapshot_retries_and_pairs(self):
        for name, rows in confirmed_retry.timing_cases():
            with self.subTest(case=name):
                self.assertEqual(weak_grace.replay(rows), list(confirmed_retry.predictions(rows)))
