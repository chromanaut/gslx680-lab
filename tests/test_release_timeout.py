"""Experiments 192 and 193. Compare both active waits on the Lite and marked A4."""

import gzip
import unittest

from lab import delivery
from lab.paths import EXAMPLES


def recording(mode, device="a4lite"):
    return EXAMPLES / f"delivery-{mode}-{device}.log.gz"


class ReleaseTimeoutTests(unittest.TestCase):
    def test_normal_and_suppressed_delivery(self):
        # Both readers use the same fixed inputs, including both releases.
        control = delivery.load(recording("single-clear"))
        expected = [(r.scan, r.contacts, r.home, r.cancel) for r in control]
        for device in ("a4lite", "a4"):
            for mode in ("single-clear", "single-clear-24", "delay-up-24", "delay-down-24"):
                with self.subTest(device=device, mode=mode):
                    label, rows = delivery.read_capture(recording(mode, device))
                    self.assertEqual(label, mode)
                    self.assertEqual([(r.scan, r.contacts, r.home, r.cancel) for r in rows], expected)
                    self.assertFalse(any(r.retries for r in rows))
                    self.assertEqual(sum(not r.rise for r in rows), 0 if mode in delivery.SINGLE else 128)

    def test_sweep_comparison(self):
        for device, joins in (("a4lite", (32, 32)), ("a4", (39, 41))):
            for mode, joined in zip(("delay-up", "delay-down"), joins, strict=True):
                with self.subTest(device=device, mode=mode):
                    old = delivery.load(recording(mode, device))
                    short = delivery.load(recording(mode + "-24", device))
                    self.assertEqual(delivery.delay_schedule(mode), delivery.delay_schedule(mode + "-24"))
                    self.assertEqual(sum(r.active for r in old[3::6]), joined)
                    for inner, tap, final in zip(old[3::6], old[4::6], old[5::6], strict=True):
                        self.assertEqual(inner.active, inner.scan == tap.scan)
                        self.assertEqual(final.scan - tap.scan, 2 if inner.active else 1)
                    self.assertEqual(sum(r.active for r in short[3::6]), 0)
                    for i in range(0, len(short), 6):
                        last, inner, tap, final = short[i+2:i+6]
                        self.assertTrue(23_000 <= inner.wake - last.end < 25_000)
                        self.assertTrue(23_000 <= final.start - tap.end < 25_000)
                        self.assertLess(inner.end, tap.rise)

    def test_reject_mislabeled_runs(self):
        for mode in ("single-clear", "delay-up", "delay-down"):
            short = mode + "-24"
            with gzip.open(recording(short), "rt") as log:
                _, *lines = log.read().splitlines()
            with self.assertRaisesRegex(ValueError, "B marker"):
                delivery.verify(mode, lines)
            with self.assertRaisesRegex(ValueError, "E marker"):
                delivery.verify(short, lines[:-1] + [lines[-1].removesuffix(" 24")])
            with gzip.open(recording(mode), "rt") as log:
                _, *original = log.read().splitlines()
            with self.assertRaisesRegex(ValueError, "B marker"):
                delivery.verify(short, original)

    def test_reject_stale_read(self):
        with gzip.open(recording("delay-up-24"), "rt") as log:
            mode, *lines = log.read().splitlines()
        # Simulate reading the preceding active report again at the timeout.
        lines[4] = lines[4].rsplit(" ", 1)[0] + " " + lines[3].split()[-1]
        with self.assertRaisesRegex(ValueError, "unexpected timeout report"):
            delivery.verify(mode, lines)
