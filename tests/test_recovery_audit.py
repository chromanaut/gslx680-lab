"""Experiment 172. Recovery comparisons on the same calibration and samples."""

import unittest
from types import SimpleNamespace

from lab import combined, recovery_audit as audit
from lab.baseline import starts


class RecoveryAuditTests(unittest.TestCase):
    def test_five_matches_combined_fixture(self):
        # The original fixture numbers its first post-calibration scan 65.
        inputs = list(combined.grids())
        rows = inputs[:1] + inputs[1:2] * 5 + inputs[2:] * 8
        previous = False
        for out, expected in zip(audit.five(rows), combined.reference(inputs), strict=True):
            report, first, status, packed, _, _ = expected
            self.assertEqual(out.report, report)
            self.assertEqual(out.status & 0xffff, status & 0xffff)
            active = bool(first >> 31 or packed >> 16)
            self.assertEqual(out.pulse, previous or active)
            previous = active

    def test_interruption_precedes_correction_or_expiry(self):
        clear = (0,) * 141
        home = (0,) * 140 + (200,)
        drop = (-280, -260) + (0,) * 139
        for rows, expected in (([home], True), ([drop] * 5 + [home], False),
                               ([clear] * 1024 + [home], False)):
            frames = [SimpleNamespace(scan=i, samples=row) for i, row in enumerate(rows, 17)]
            self.assertEqual(audit.interrupted(frames, audit.five(rows)), expected)

    def test_a4_tap_gains_and_unchanged_miss(self):
        runs = list(starts("grid-onsets-a4"))[1::2]
        for n, group, gained in ((1, "uninterrupted", 0), (3, "interrupted", 1)):
            start, frames = runs[n - 1]
            kind, before, after, diff = audit.compare("held", "grid-onsets", n, frames, start)
            self.assertEqual(kind, group)
            self.assertEqual((before["hits"], after["hits"], diff["gained_taps"]), (0, gained, gained))
            self.assertEqual(after["split"], 0)
            self.assertEqual(diff["changed"] > 0, bool(gained))

    def test_lite_hold_fragmentation_and_missing_second_finger(self):
        runs = list(starts("retry-lifts-a4lite"))[1::2]
        start, frames = runs[0]
        _, before, after, diff = audit.compare("held", "retry-lifts", 1, frames, start)
        self.assertEqual((before["runs"], after["runs"], diff["more_runs"]), (4, 6, 1))
        self.assertEqual((after["hold_hits"], after["hold_scans"]), (377, 398))
        start, frames = runs[3]
        _, before, after, diff = audit.compare("held", "retry-lifts", 4, frames, start)
        self.assertEqual((before["mixed"], after["mixed"], after["pair_scans"]), (0, 180, 180))
        self.assertEqual((after["both"], after["switches"], diff["lost"]), (0, 0, 0))
