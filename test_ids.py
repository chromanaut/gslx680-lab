import gzip
from itertools import groupby, pairwise
from pathlib import Path
import struct
import unittest

import ids


class ControllerIDTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with gzip.open(Path(__file__).with_name("examples") / "ids.log.gz", "rt", encoding="ascii") as log:
            cls.lines = list(log)
        cls.labels = ids.verify(cls.lines)

    def test_input_pages_contain_no_answers(self):
        pages = ids.input_pages()
        self.assertEqual(pages[::129], bytes(range(16, 150)))
        for page, line in enumerate(self.lines):
            observed = [int(w, 16) for w in line.split()[2:]]
            # Remove only the controller's output nibble from the second word.
            for i in range(1, 32, 2):
                observed[i] &= 0x0fffffff
            self.assertEqual(struct.unpack_from("<32I", pages, 129 * page + 1), tuple(observed))

    def test_recorded_pressure_changes_and_survivor(self):
        recorded = self.labels[:2010]
        self.assertEqual(recorded.count([]), 15)
        pairs = [list(group) for n, group in groupby(recorded, len) if n == 2]
        self.assertEqual(list(map(len, pairs)), [59, 80, 51, 260, 161, 280, 366])
        self.assertEqual(sum(a != b for run in pairs for a, b in pairwise(run)), 42)
        self.assertEqual(recorded.count([2]), 53)

    def test_synthetic_crossing_and_resets(self):
        runs = [list(g) for active, g in groupby(self.labels[2010:], lambda x: x != []) if active]
        paths = dict(zip(ids.CASES, runs[:len(ids.CASES)], strict=True))
        self.assertEqual(paths["wide"], [[2, 1]] * 13)
        self.assertEqual(paths["endpoints"], [[2, 1], [1, 2]])  # sparse samples swap IDs
        self.assertEqual(self.labels.count(None), 7)
        controls = runs[len(paths):]
        self.assertEqual(controls[:4], [[[1, 2], None, [1]]] * 4)
        self.assertEqual(controls[4:], [
            [[1], None, [1]],                         # ambiguous join
            [[1], [2, 1], [2], [2], [2, 1]],          # survivor keeps ID 2
            [[2, 1], [1, 2]],                         # equal x
            [[1, 2], [1, 2]],                         # whole-pair cost
            [[1, 2], [2, 1]],                         # opposite corners
        ])

    def test_reject_corrupt_or_incomplete_replay(self):
        for index, word, error in ((4, "106002be", "input"), (5, "80000000", "ID code"),
                                   (5, "10000000", "ID code")):
            fields = self.lines[0].split()
            fields[index] = word
            with self.assertRaisesRegex(ValueError, error):
                ids.verify([" ".join(fields), *self.lines[1:]])
        with self.assertRaisesRegex(ValueError, "page"):
            ids.verify(self.lines[1:])
        with self.assertRaisesRegex(ValueError, "incomplete"):
            ids.verify(self.lines[:-1])
