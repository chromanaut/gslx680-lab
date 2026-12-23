"""Experiment 128. Check the controls used for the SPARC replay."""

import unittest

from lab.peak_support import compare
from lab.secondary_probe import additional


class SecondaryProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = {name: compare(rows)["Separate"] for name, rows in additional()}

    def test_tied_spike_only_vetoes_when_it_wins(self):
        kept = self.frames["tied weaker"][6]
        self.assertTrue(kept.extra)
        self.assertEqual(kept.report, ([(1, (288, 480))], False, False))
        veto = self.frames["tied leader"][6]
        self.assertFalse(veto.extra)
        self.assertFalse(veto.pulse)

    def test_plateau_and_ordinary_bypass(self):
        frames = self.frames["flat secondary"][6:9]
        self.assertEqual([f.extra for f in frames], [True, False, True])
        pair = [(1, (288, 480)), (2, (512, 32))]
        raw = [(1, (32, 864)), (2, (608, 32))]
        self.assertEqual([f.report[0] for f in frames], [pair, raw, pair])

    def test_outside_neighbor_half_step(self):
        frames = self.frames["outside half step"]
        self.assertEqual([len(f.report[0]) for f in frames[6:9]], [1, 0, 2])
        self.assertEqual([f.pulse for f in frames[6:11]], [True, True, True, True, False])

    def test_maximum_peak_count(self):
        frames = self.frames["twelve peaks"]
        self.assertEqual(frames[6].report, ([(1, (32, 800))], False, False))
        self.assertEqual(frames[7].report, ([], False, True))
        self.assertEqual([f.pulse for f in frames[6:10]], [True, True, True, False])
        self.assertEqual(self.frames["distinct limits"][6].report, ([], False, True))
