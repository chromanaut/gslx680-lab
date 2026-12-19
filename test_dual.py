import gzip
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from dual import decode, fixture_pages, fixtures, replay


EXAMPLES = Path(__file__).with_name("examples")


class DualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.inputs = fixtures()
        with gzip.open(EXAMPLES / "dual-fixed-a4.log.gz", "rt", encoding="ascii") as log:
            cls.records = {(int(line.split()[1], 16) - 65) % 16: line.strip() for line in log}

    def test_input_pages(self):
        blob = fixture_pages()
        self.assertEqual(blob[::129], bytes(range(24, 60)))
        data = b"".join(blob[i+1:i+129] for i in range(0, len(blob), 129))
        for i, grid in enumerate(self.inputs):
            self.assertEqual(struct.unpack_from("<142h", data, i * 284), (*grid, 0))
        self.assertEqual(data[16 * 284:], bytes(64))

    def test_both_readers(self):
        for reader, counts in (("a4", [46, 66, 131]), ("a4lite", [46, 61, 136])):
            fixed = replay(EXAMPLES / f"dual-fixed-{reader}.log.gz")
            idle = replay(EXAMPLES / f"dual-idle-{reader}.log.gz")
            self.assertEqual(list(map(len, fixed)), counts)
            self.assertEqual(list(map(len, idle)), [194, 0, 0])

    def test_peak_order_bezel_and_truncation(self):
        def result(i):
            return decode(self.records[i], 0, self.inputs)[1:3]

        self.assertEqual(result(4)[1], [(404, 486), (274, 491)])  # pinch
        self.assertEqual(result(5)[1], [(418, 480), (240, 486)])  # tied peaks
        self.assertEqual(result(8), ("bezel", []))
        self.assertEqual(result(9), ("bezel", [(32, 480)]))
        self.assertEqual(result(10), ("bezel", [(608, 32), (32, 864)]))
        self.assertEqual(result(11)[1], [(608, 864), (32, 32)])
        self.assertEqual(result(12)[1], [(64, 864), (544, 864)])
        self.assertEqual(result(13)[1], [(288, 480), (224, 96)])
        self.assertEqual(result(14), (None, []))
        self.assertEqual(result(15)[1], [(32, 480), (607, 480)])

    def test_bad_slots_and_wrong_input(self):
        body, first, second = self.records[4].rsplit(" ", 2)
        bad = [f"{body} {second} {first}", f"{body} {first} 00000000",
               self.records[7][:-8] + second, self.records[0][:-8] + first,
               body, "D" + self.records[4][1:]]
        for record in bad:
            with self.assertRaises(ValueError):
                decode(record, 0, self.inputs)
        with self.assertRaisesRegex(ValueError, "unexpected replay grid"):
            decode(self.records[4], 0, self.inputs[1:] + self.inputs[:1])

    def test_require_every_fixture(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "partial.log"
            path.write_text(self.records[4] + "\n", encoding="ascii")
            with self.assertRaisesRegex(ValueError, "incomplete"):
                replay(path)
