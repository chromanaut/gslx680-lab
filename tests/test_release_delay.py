"""Experiment 191. The queued tap edge can repeat the timeout's report."""

from collections import Counter
import gzip
import unittest

from lab import delivery
from lab.paths import EXAMPLES


def recording(mode):
    return EXAMPLES / f"delivery-{mode}-a4lite.log.gz"


class DelayTests(unittest.TestCase):
    def test_lite_sweeps(self):
        for mode, expected, retries in (("delay-up", (0, 0, 0, 0, 8, 8, 8, 8), 24),
                                        ("delay-down", (0, 0, 0, 2, 6, 8, 8, 8), 26)):
            label, rows = delivery.read_capture(recording(mode))
            self.assertEqual(label, mode)
            joined = Counter()
            for delay, inner, tap in zip(delivery.delay_schedule(mode), rows[3::6], rows[4::6], strict=True):
                self.assertLessEqual(abs(inner.start - inner.wake - delay), 100)
                self.assertEqual(inner.active, inner.scan == tap.scan)
                if inner.active:
                    self.assertLess(tap.rise, inner.end)
                joined[delay] += inner.active
            self.assertEqual(tuple(joined[d] for d in delivery.DELAYS), expected)
            self.assertEqual(sum(r.retries for r in rows[3::6]), retries)
            self.assertEqual(sum(r.active for r in rows[5::6]), 0)
            self.assertIn("32 separate, 32 joined", delivery.replay(recording(mode)))

    def test_reject_bad_sweep(self):
        with gzip.open(recording("delay-up"), "rt") as log:
            mode, *lines = log.read().splitlines()
        with self.assertRaisesRegex(ValueError, "delay"):
            delivery.verify("delay-down", lines)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            delivery.verify(mode, lines[:5] + lines[6:])
        for i, error in ((4, "timeout source"), (5, "timeout delay"), (6, "IRQ timing")):
            bad = lines.copy()
            fields = bad[i].split()
            fields[1] = "1"
            bad[i] = " ".join(fields)
            with self.assertRaisesRegex(ValueError, error):
                delivery.verify(mode, bad)

    def test_reject_duplicate_from_wrong_pair(self):
        with gzip.open(recording("delay-up"), "rt") as log:
            mode, *lines = log.read().splitlines()
        # Preserve the valid timing but substitute a self-consistent burst
        # from the first tap for the last pair's delayed timeout.
        lines[-5] = lines[-5].rsplit(" ", 1)[0] + " " + lines[6].split()[-1]
        with self.assertRaisesRegex(ValueError, "unexpected timeout report"):
            delivery.verify(mode, lines)
