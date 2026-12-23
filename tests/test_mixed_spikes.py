"""Experiment 131. Challenge the second slot with measured shapes and injected peaks."""

import unittest

from lab.mixed_peaks import pair_counts, spike_counts


class MixedSpikeTests(unittest.TestCase):
    def test_mask_either_finger(self):
        self.assertEqual(pair_counts(), dict(trials=2514, Separate=2459, Independent=2459, Disjoint=2083))

    def test_spikes_with_recorded_history(self):
        counts, cases = spike_counts()
        self.assertEqual(counts, dict(trials=49502, Separate=5))
        self.assertEqual(cases, [])

    def test_spikes_on_isolated_shapes(self):
        counts, cases = spike_counts(synthetic=True)
        self.assertEqual(counts, dict(trials=97200, Separate=21, Independent=3, Disjoint=3))
        self.assertEqual(cases, [("local-touch", 549, c) for c in (57, 73, 77)])
