"""Experiments 194 and 195. The viewer and the touch task share a clock, not a log queue."""

import gzip
import unittest

from lab import reader_load
from lab.paths import EXAMPLES


class ReaderLoadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with gzip.open(EXAMPLES / "reader-load-24-a4lite.log.gz", "rt") as log:
            cls.lines = log.read().splitlines()

    def test_lite(self):
        reads, windows = reader_load.verify(self.lines)
        self.assertEqual(len(reads), 1659)
        self.assertEqual(len(windows), 12)
        self.assertEqual(reader_load.summary(reads, windows).splitlines(), [
            "276 separate pairs, 3 trailing reads, 1659 reads, no retries",
            "552 lifts on first clear, wait 24049..24202 us",
            "minimum clear completion to next tap IRQ 7171 us",
            "next: 223 reads, 74 lifts",
            "previous: 206 reads, 70 lifts",
            "open: 85 reads, 27 lifts",
            "close: 145 reads, 48 lifts",
            "page: 71 clear-to-tap intervals, minimum margin 7415 us",
            "menu: 37 clear-to-tap intervals, minimum margin 7411 us",
        ])

    def test_marked_a4(self):
        with gzip.open(EXAMPLES / "reader-load-24-a4.log.gz", "rt") as log:
            reads, windows = reader_load.verify(log)
        self.assertEqual(reader_load.summary(reads, windows).splitlines(), [
            "277 separate pairs, 3 trailing reads, 1665 reads, no retries",
            "554 lifts on first clear, wait 24049..24139 us",
            "minimum clear completion to next tap IRQ 7182 us",
            "next: 90 reads, 30 lifts",
            "previous: 99 reads, 32 lifts",
            "open: 92 reads, 30 lifts",
            "close: 103 reads, 35 lifts",
            "page: 31 clear-to-tap intervals, minimum margin 7291 us",
            "menu: 32 clear-to-tap intervals, minimum margin 7261 us",
        ])

    def test_margin_requires_clear_and_tap_in_one_transition(self):
        reads, _ = reader_load.verify(self.lines)
        clear, tap = reads[3:5]
        # Split the interval between consecutive actions. The lift still counts.
        split = [(clear.start, clear.end), (clear.end + 1, tap.irq)]
        result = reader_load.summary(reads[:6], split)
        self.assertIn("next: 1 reads, 1 lifts", result)
        self.assertIn("page: 0 clear-to-tap intervals, minimum margin unmeasured", result)
        whole = reader_load.summary(reads[:6], [(clear.start, tap.irq)])
        self.assertIn(f"page: 1 clear-to-tap intervals, minimum margin {tap.irq - clear.end} us", whole)

    def change(self, prefix, field, value):
        lines = self.lines.copy()
        index = next(i for i, line in enumerate(lines) if line.startswith(prefix))
        words = lines[index].split()
        words[field] = str(value)
        lines[index] = " ".join(words)
        return lines

    def test_dropped_stale_or_retried(self):
        for lines in (self.lines[1:], self.change("D 4 ", 5, 27), self.change("D 4 ", 5, 29),
                      self.change("D 4 ", 6, 2), self.change("D 5 ", 7, 0)):
            with self.assertRaises(ValueError):
                reader_load.verify(lines)

    def test_deadline_and_source(self):
        previous = int(next(s for s in self.lines if s.startswith("D 3 ")).split()[4])
        reader_load.verify(self.change("D 4 ", 3, previous + 24000))
        for lines in (self.change("D 4 ", 3, previous + 23999), self.change("D 4 ", 2, previous + 24000),
                      self.change("D 3 ", 2, 0)):
            with self.assertRaises(ValueError):
                reader_load.verify(lines)

    def test_missing_action_or_wrong_destination(self):
        for lines in (self.change("E 0 ", 4, 0), self.change("E 2 ", 3, 0),
                      self.change("E 3 ", 3, 1), [s for s in self.lines if not s.startswith("E 11 ")]):
            with self.assertRaises(ValueError):
                reader_load.verify(lines)

    def test_checks_coverage_by_time(self):
        start = int(next(s for s in self.lines if s.startswith("B 0 ")).split()[2])
        with self.assertRaisesRegex(ValueError, "without a release"):
            reader_load.verify(self.change("E 0 ", 2, start + 1))
