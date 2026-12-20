import gzip
from itertools import groupby
from pathlib import Path
import unittest

import combined
import delivery


EXAMPLES = Path(__file__).parent / "examples"


class DeliveryTests(unittest.TestCase):
    def test_inputs_match_recorded_cycle(self):
        rows = delivery.load(EXAMPLES / "delivery-normal-a4.log.gz")
        reports = {r.scan: (r.contacts, r.home, r.cancel) for r in rows}
        active = False
        for scan, (report, *_) in enumerate(combined.reference(delivery.grids()), 65):
            # Only an active scan and the first clear after it should pulse.
            current = any(report)
            self.assertEqual(reports.get(scan), report if current or active else None)
            active = current

    def test_fixed_and_idle(self):
        for device in ("a4", "a4lite"):
            self.assertEqual(delivery.load(EXAMPLES / f"delivery-idle-{device}.log.gz"), [])
            normal = delivery.load(EXAMPLES / f"delivery-normal-{device}.log.gz")
            missing = delivery.load(EXAMPLES / f"delivery-missing-{device}.log.gz")
            self.assertEqual(len(normal), 384)
            self.assertTrue(all(r.rise for r in normal))
            self.assertEqual(sum(r.cancel for r in missing), 32)
            self.assertEqual(sum(r.home and len(r.contacts) == 2 for r in missing), 32)
            self.assertEqual(sum(not r.rise for r in missing), 128)
            self.assertTrue(all(r.rise or not r.active for r in missing))
            self.assertFalse(any(r.retries for r in normal + missing))

    def test_reject_bad_delivery(self):
        with gzip.open(EXAMPLES / "delivery-missing-a4.log.gz", "rt", encoding="ascii") as log:
            mode = log.readline().strip()
            lines = log.read().splitlines()
        for i, column, value in (
            (0, 2, "47534c48"),                 # wrong program
            (1, 1, "0"),                        # timeout while idle
            (1, 1, lines[1].split()[3]),        # edge after read
            (2, 4, lines[1].split()[4]),        # stale report
            (3, 1, lines[3].split()[2]),        # pulse on suppressed release
            (3, 2, str(int(lines[2].split()[3]) + 20000)),  # early timeout
            (11, 4, lines[11].split()[4].replace("0081", "0080")),  # lost cancellation
            (-1, 3, "65"),                      # stopped heartbeat
        ):
            with self.subTest(row=i, column=column):
                changed = lines.copy()
                fields = changed[i].split()
                self.assertNotEqual(fields[column], value)
                fields[column] = value
                changed[i] = " ".join(fields)
                with self.assertRaises(ValueError):
                    delivery.verify(mode, changed)
        with self.assertRaises(ValueError):
            delivery.verify(mode, lines[:-1])
        with self.assertRaises(ValueError):
            delivery.verify(mode, lines[:-2] + lines[-1:])

    def test_live_gestures(self):
        expected = [
            ((1,), False), ((), False),                         # tap and release
            ((1,), False), ((1, 2), False), ((2,), False), ((), False),
            ((), True), ((1,), True), ((), True), ((), False),  # Home outlasts finger
        ]
        for device in ("a4", "a4lite"):
            rows = delivery.load(EXAMPLES / f"delivery-touch-{device}.log.gz")
            self.assertTrue(all(r.rise and not r.retries and not r.cancel for r in rows))
            states = [(tuple(f for f, _ in r.contacts), r.home) for r in rows]
            self.assertEqual([state for state, _ in groupby(states)], expected)
            for row in rows:
                if len(row.contacts) == 2:
                    self.assertLess(row.contacts[0][1][0], row.contacts[1][1][0])
