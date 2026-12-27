"""Experiment 176. Check initial shape without changing ongoing contacts."""

import unittest

from lab import margin_probe, onset_baseline, plateau
from lab.baseline import starts


class PlateauTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(plateau.prefixes())

    def test_six_distinct_inputs(self):
        self.assertEqual(len(self.cases), 6)
        shapes = []
        for rows, copies in self.cases:
            self.assertEqual(copies, 8)
            model = plateau.Onset(0)
            before = list(margin_probe.predictions(rows, model=model))
            after = plateau.replay(rows)
            self.assertEqual(before[:-1], after[:-1])
            self.assertTrue(before[-1].extra)
            self.assertFalse(after[-1].report[0] or after[-1].pulse)
            shape, = model.starts.values()
            self.assertEqual((shape.spread, shape.independent), (0, 24))
            shapes.append(shape.levels[0])
        self.assertEqual(sorted(shapes), [197, 197, 226, 226, 366, 366])

    def test_spread_and_independent_rise_boundaries(self):
        rows, _ = self.cases[0]
        for drift in (-16, 0, 16):
            for spread in (63, 64):
                for witness in (23, 24):
                    case = plateau.vary(rows, spread, drift, witness)
                    outputs = dict(plateau.variants(case))
                    self.assertEqual(outputs["Retry"][-1].extra, witness == 24)
                    self.assertEqual(outputs["Spread"][-1].extra, spread == 64 and witness == 24)

    def test_recheck_until_first_report_only(self):
        rows, _ = self.cases[0]
        sharp = plateau.vary(rows, 64, 0, 24)[-1]
        # Start flat, steepen, flatten again, then lift.
        case = (*rows, sharp, rows[-1], rows[3], rows[3])
        before, after = dict(plateau.variants(case)).values()
        self.assertEqual([o.extra for o in after[-5:]], [False, True, True, False, False])
        self.assertEqual([o.pulse for o in after[-5:]], [False, True, True, True, False])
        self.assertEqual(after[-4:], before[-4:])

    def test_flat_background_is_not_a_flat_peak(self):
        for depth in (144, 220):
            rows = onset_baseline.burst([(0,) * 141] * 21, 1, neighbor=depth)
            before, after = dict(plateau.variants(rows)).values()
            self.assertEqual(after, before)
            self.assertTrue(all(o.extra for o in after[9:]))

    def test_gentle_lite_onset(self):
        _, frames = list(starts("gentle-center-a4lite"))[1]
        rows = [f.samples for f in frames]
        model = plateau.Onset(64)
        result = list(margin_probe.predictions(rows, model=model))
        self.assertEqual(result, dict(plateau.variants(rows))["Retry"])
        self.assertEqual(model.starts[572], plateau.Shape((183, 173, 162, 94), 77))

        # Construct a return with the same five measurements, without copying
        # any sensor grid from the recording. The other cells stay synthetic.
        target = model.starts[572]
        prefix, _ = self.cases[0]
        row = list(prefix[-1])
        shifts = plateau.replay(prefix[:-1])[-1].shifts
        for cell, level in zip(plateau.neighbor_gates.DROP_CELLS, target.levels, strict=True):
            row[cell] = level - shifts[cell]
        row[52] = int(target.independent)
        synthetic = plateau.Onset(64)
        out = list(margin_probe.predictions((*prefix[:-1], tuple(row)), model=synthetic))
        self.assertEqual(list(synthetic.starts.values()), [target])
        self.assertTrue(out[-1].extra)
