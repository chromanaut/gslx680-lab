import gzip
from itertools import groupby
import struct
import unittest

from lab import combined, delivery
from lab.paths import EXAMPLES


def tap_sequence(mode):
    """Generate a synthetic wire trace from the independent Python controller model."""
    signature = "47534c49" if mode == "taps-missing" else "47534c48"
    yield f"B 100000 {signature} 65"
    active = False
    end = 100000
    sequence = list(combined.reference(delivery.tap_grids()))[6:22]
    for i, (report, *_) in enumerate(sequence * delivery.CYCLES):
        scan = 71 + i
        edge = 210000 + i * 18500
        contacts, home, cancel = report
        if home or cancel:
            raise ValueError("unexpected Home or cancellation")
        down = bool(contacts)
        if not (down or active):
            continue
        if mode == "taps-skip" and down and not active:
            yield f"K {edge}"
        else:
            rise, start = edge, edge + 30
            if not down and mode == "taps-missing":
                rise, start = 0, end + 30000
            end = start + 2650
            header = scan << 16 | 0x8000 | len(contacts)
            slot = 0
            if down:
                [(ident, (x, y))] = contacts
                slot = ident << 28 | (896 - y) << 16 | x
            burst = struct.pack("<6I", header, slot, 0, 0, scan, header)
            yield f"D {rise} {start} {end} {burst.hex()}"
        active = down
    yield f"E {edge} {signature} {scan}"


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

    def test_tap_delivery(self):
        for mode in delivery.TAPS:
            with self.subTest(mode=mode):
                events = delivery.verify(mode, list(tap_sequence(mode)))
                skipped = mode == "taps-skip"
                self.assertEqual(len(events), 256 if skipped else 384)
                self.assertEqual(sum(not r.rise for r in events), 128 if mode == "taps-missing" else 0)
                complete = [b.scan for a, b in zip(events, events[1:]) if a.active and not b.active]
                self.assertEqual(sum((scan - 71) % 8 == 1 for scan in complete), 0 if skipped else 64)
                self.assertEqual(sum((scan - 71) % 8 == 6 for scan in complete), 64)

    def test_marked_a4_matches_tap_model(self):
        for mode in delivery.TAPS:
            with self.subTest(mode=mode):
                path = EXAMPLES / f"delivery-{mode}-a4.log.gz"
                recorded_mode, rows = delivery.read_capture(path)
                self.assertEqual(recorded_mode, mode)
                model = delivery.verify(mode, list(tap_sequence(mode)))
                for actual, expected in zip(rows, model, strict=True):
                    self.assertEqual(actual.scan, expected.scan)
                    self.assertEqual(actual.contacts, expected.contacts)
                    self.assertEqual(bool(actual.rise), bool(expected.rise))
                    self.assertEqual(actual.retries, 0)
                output = delivery.replay(path)
                short = 0 if mode == "taps-skip" else 64
                self.assertIn(f"one scan {short}/64, three scans 64/64", output)
                self.assertEqual("64 clears without a press" in output, mode == "taps-skip")
                if mode == "taps":
                    self.assertIn("first read completion to clear IRQ 15321 us (min)", output)
                    self.assertIn("first read completion to clear IRQ 51985 us (min)", output)

    def test_reject_wrong_tap_sequence(self):
        mode = "taps-skip"
        lines = list(tap_sequence(mode))
        for i, replacement in (
            (1, "K 0"),                         # missing edge
            (1, lines[3]),                      # skipped edge after the next read
            (2, lines[1]),                      # skipped clear
            (3, lines[2]),                      # read instead of skipping
            (4, lines[5]),                      # lost the second active scan
            (6, lines[6].replace("D ", "K ")),  # lost release
        ):
            changed = lines.copy()
            changed[i] = replacement
            with self.subTest(i=i), self.assertRaises(ValueError):
                delivery.verify(mode, changed)
        with self.assertRaises(ValueError):
            delivery.verify("taps", lines)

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
