import gzip
from pathlib import Path
import struct
import unittest

import multi


def frame(scan, slots=(), cancel=False):
    header = ((scan & 0xffff) << 16) | 0x8000 | (cancel << 8) | len(slots)
    return struct.pack("<6I", header, *slots, *([0] * (3 - len(slots))), scan, header)


def unpack(data):
    return struct.unpack("<6I", data)


EXAMPLES = Path(__file__).with_name("examples")


class MultiTests(unittest.TestCase):
    def test_recorded_polls(self):
        for reader, retries, scans in (("a4", 238, 360), ("a4lite", 243, 358)):
            with gzip.open(EXAMPLES / f"multi-{reader}.log.gz", "rt", encoding="ascii") as log:
                lines = log.read().splitlines()
            multi.summarize(lines)
            rows = [multi.parse(line) for line in lines]
            self.assertEqual(len({row[0] for row in rows}), scans)
            self.assertTrue(all((b[0] - a[0]) % (1 << 32) <= 1 for a, b in zip(rows, rows[1:])))
            attempts = [len(row[3]) for row in rows]
            self.assertEqual(max(attempts), 2)
            self.assertEqual(attempts.count(2), retries)
            for _, _, _, reads in rows:
                if len(reads) == 2:
                    self.assertNotEqual(reads[0][0], reads[0][-1])

    def test_mixed_coordinate_during_lift(self):
        with gzip.open(EXAMPLES / "multi-a4.log.gz", "rt", encoding="ascii") as log:
            lines = log.read().splitlines()
        _, report, _, (first, retry) = multi.parse(lines[22])
        self.assertEqual((first[0] & 255, first[-1] & 255), (2, 1))
        self.assertEqual(first[1] & 0xffff, 356)
        self.assertEqual(retry[1] & 0xffff, 500)
        self.assertEqual(report, ([(2, (500, 300))], False, False))
        with self.assertRaises(ValueError):
            multi.decode(first)

    def test_wire_order_and_home(self):
        # Two opposite corners, then Home. The ID nibble is on raw X.
        wire = bytes.fromhex("03803412 20006013 60022020 2010a003 34127856 03803412")
        scan, result = multi.decode(unpack(wire))
        self.assertEqual(scan, 0x56781234)
        self.assertEqual(result, ([(1, (32, 32)), (2, (608, 864))], True, False))
        self.assertEqual(multi.decode(unpack(frame(0))), (0, ([], False, False)))
        self.assertEqual(multi.decode(unpack(frame(1, [0x225401f4])))[1],
                         ([(2, (500, 300))], False, False))
        self.assertEqual(multi.decode(unpack(frame(2, [multi.HOME], True)))[1], ([], True, True))

    def test_id_order_and_cancel(self):
        seq = list(multi.reference())
        self.assertEqual(len(seq), 32)
        self.assertEqual(seq[19], ([(1, (100, 300)), (2, (500, 300))], True, False))
        self.assertEqual(seq[20][0], seq[19][0])
        self.assertEqual(seq[22], ([(2, (500, 300))], True, False))
        self.assertEqual(seq[26], ([], True, True))
        self.assertEqual(seq[27], ([(1, (500, 300))], False, False))
        self.assertEqual([i for i, (_, _, cancel) in enumerate(seq) if cancel], [13, 26, 29])

    def test_invalid_slots(self):
        a, b = 0x12540064, 0x225401f4
        for slots in ([0], [a, a], [b, a], [multi.HOME, a], [multi.HOME, multi.HOME],
                      [0x32540064], [0x12541064], [0x1254001f], [0x13610064]):
            with self.assertRaises(ValueError):
                multi.decode(unpack(frame(8, slots)))
        with self.assertRaises(ValueError):
            multi.decode(unpack(frame(8, [a], True)))
        with self.assertRaises(ValueError):
            multi.decode((0x8000, 0, b, 0, 0, 0x8000))

    def test_every_byte_boundary(self):
        for scan in (0, 0xff, 0xffff, 0xffffff, 0xffffffff):
            old = frame(scan, [0x12540064, 0x225401f4, multi.HOME])
            new = frame((scan + 1) & 0xffffffff, [0x22000020])
            for cut in range(25):
                burst = old[:cut] + new[cut:]
                if multi.consistent(unpack(burst)):
                    self.assertIn(burst, (old, new))

    def test_publication_order(self):
        # Split a burst before or after each intermediate state of the publisher.
        old = frame(0xffffffff, [0x12540064, 0x225401f4, multi.HOME])
        new = frame(0, [multi.HOME], True)
        partial = list(unpack(old))
        for slot, value in [(5, 0), (0, 0), (1, 0), (2, 0), (3, 0), (1, multi.HOME),
                            (4, 0), (5, unpack(new)[5]), (0, unpack(new)[0])]:
            partial[slot] = value
            interim = struct.pack("<6I", *partial)
            for cut in range(25):
                for burst in (old[:cut] + interim[cut:], interim[:cut] + new[cut:]):
                    if multi.consistent(unpack(burst)):
                        self.assertIn(burst, (old, new))
        self.assertEqual(interim, new)

    def test_complete_sequence(self):
        reference = list(multi.reference())
        lines = []
        for i in range(multi.SAMPLES):
            scan = (i - 64) & 0xffffffff
            contacts, home, cancel = reference[scan % 32]
            slots = [(finger << 28) | ((896 - y) << 16) | x for finger, (x, y) in contacts]
            if home:
                slots.append(multi.HOME)
            lines.append("M 2500 " + frame(scan, slots, cancel).hex())
        self.assertIn("2048 verified", multi.summarize(lines))
        with self.assertRaisesRegex(ValueError, "backwards"):
            multi.summarize([lines[1], lines[0]])
        with self.assertRaisesRegex(ValueError, "unexpected report"):
            multi.summarize(["M 2500 " + frame(21).hex()])

    def test_retry_log(self):
        valid = frame(0).hex()
        bad = bytes(24).hex()
        self.assertEqual(multi.parse(f"M 5100 {bad} {valid}")[0], 0)
        for data in (bad, valid + valid, f"{valid} {valid}", f"{bad} " * 4 + valid):
            with self.assertRaises(ValueError):
                multi.parse(f"M 5100 {data}")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            multi.summarize([f"M 2500 {valid}"])
