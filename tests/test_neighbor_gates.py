"""Experiment 168. Check the two limits on real returns and known disturbances."""

import unittest

from lab import confirmed_retry, live_pairs, neighbor_gates as gates, onset_baseline
from lab.baseline import starts
from lab.distant_probe import grid
from lab.rise_probe import proposal


FLAT = [(0,) * 141] * 21


class NeighborGateTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = list(starts("retry-lifts-a4lite"))[1::2]

    def test_control_matches_confirmed_retry(self):
        for name, rows in confirmed_retry.cases():
            with self.subTest(case=name):
                self.assertEqual(gates.replay(rows, (24, 24)), list(confirmed_retry.predictions(rows)))

    def test_separate_onset_and_continuation_boundaries(self):
        for pulse, active in (
            ((19,), set()), ((20,), {0}), ((24, 16), {0, 1}), ((24, 15), {0}),
        ):
            rows = gates.disturbance(FLAT, pulse)
            self.assertEqual(gates.false_contacts(rows, (20, 16), four=True), active)
        counts = gates.stress([FLAT], (24, 20))
        self.assertEqual([c["longer"] for c in counts.values()], [0, 0, 1, 1])
        counts = gates.stress([FLAT], (20,))
        self.assertEqual([c["new"] for c in counts.values()], [0, 1, 0, 1])

    def test_provisional_scan_does_not_relax_confirmation(self):
        drop = grid(62, 67, 72, 77)
        prefix = [grid(contact=(140,))] + [drop] * 15 + [proposal(drop, {62: 197})] * 9
        for limit in (16, 24):
            hits = [proposal(drop, {62: 198, 67: 64, 72: 64, 77: 32, 52: v}) for v in (24, limit)]
            out = gates.replay(prefix + hits + [drop] * 2, (24, 16))
            self.assertEqual([f.pulse for f in out[-4:]], [False, limit == 24, limit == 24, False])

    def test_original_false_holds_remain(self):
        for depth in (144, 220):
            rows = onset_baseline.burst(FLAT, 1, neighbor=depth)
            for rule in gates.RULES:
                self.assertEqual(gates.false_contacts(rows, rule), set(range(12)))

    def test_live_tap_and_lift(self):
        for n, starts_at, ends_at in (
            (2, (None, 553, None, 553), (None, 553, None, 555)),
            (4, (565, 564, 565, 564), (573, 573, 575, 575)),
        ):
            start, frames = self.runs[n - 1]
            window = gates.tap(frames, "retry-lifts", n)
            for rule, first, last in zip(gates.RULES, starts_at, ends_at, strict=True):
                out = gates.replay([f.samples for f in frames], rule)
                metrics = gates.measure(frames, out, window)
                scans = [f.scan for f, o in zip(frames, out, strict=True)
                         if 550 <= f.scan <= 580 and o.report[0]]
                self.assertEqual(scans, [] if first is None else list(range(first, last + 1)))
                if n == 2:
                    self.assertEqual(metrics["hits"], int(first is not None))
                    self.assertFalse(metrics["late_tap"] or metrics["split"])
                else:
                    self.assertEqual(live_pairs.compare(start, frames, out)["mixed"], 180)
                    self.assertEqual(metrics["pairs"], 0)
