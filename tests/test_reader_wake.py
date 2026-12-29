"""Experiment 196. Keep an incomplete capture distinct from a successful wake test."""

import gzip
import unittest

from lab import reader_wake
from lab.paths import EXAMPLES


def recording(name):
    with gzip.open(EXAMPLES / f"reader-wake-{name}.log.gz", "rt") as log:
        return log.read().splitlines()


class ReaderWakeTests(unittest.TestCase):
    def setUp(self):
        self.partial = recording("partial-a4")

    def test_overflow_requires_explicit_partial_replay(self):
        with self.assertRaisesRegex(ValueError, "22 reads lost"):
            reader_wake.verify(self.partial)
        result = reader_wake.verify(self.partial, allow_partial=True)
        self.assertEqual(reader_wake.summary(*result).splitlines(), [
            "INCOMPLETE: 22 reads lost, counts cover only retained records",
            "1326 sleeps, 39705171 us asleep, 200 reads",
            "8 contacts, 7 lifts, 6 downs with GPIO wake",
            "188 timer stops, no timeouts",
            "5 repeated scans, no events from repeats",
            "contact starts per group: 1 1 1 1 1 1 1 1",
            "6/8 groups began with GPIO wake",
            "GPIO wake callback to down read 155..170 us",
        ])

    def test_full_capture_separates_wake_from_continuity(self):
        result = reader_wake.verify(recording("a4"))
        self.assertEqual(reader_wake.summary(*result).splitlines(), [
            "1363 sleeps, 40792081 us asleep, 168 reads",
            "13 contacts, 13 lifts, 11 downs with GPIO wake",
            "152 timer stops, no timeouts",
            "3 repeated scans, no events from repeats",
            "contact starts per group: 1 1 1 1 1 1 6 1",
            "8/8 groups began with GPIO wake",
            "Gesture count differs from the eight cues",
            "GPIO wake callback to down read 153..170 us",
        ])
        reads = result[0]
        starts = [group[0] for group in reader_wake.groups(reads)]
        self.assertTrue(all(r.source == 3 for r in starts))
        self.assertEqual([b.scan for a, b in zip(reads, reads[1:]) if a.scan == b.scan],
                         [5282, 5782, 5782])
        self.assertTrue(all(r.source == 1 for r in reads if r.kind == 5))

    def test_reject_gap_during_contact(self):
        rows = recording("a4")
        fields = rows[2].split()
        fields[5] = str(int(fields[5]) + 1)
        rows[2] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "unexpected scan"):
            reader_wake.verify(rows)

    def test_reject_no_sleep_or_expired_timer(self):
        for field, value in ((3, "0"), (4, "0"), (7, "1")):
            rows = recording("a4")
            fields = rows[0].split()
            fields[field] = value
            rows[0] = " ".join(fields)
            with self.assertRaises(ValueError):
                reader_wake.verify(rows)

    def test_incomplete_even_if_loss_counter_cleared(self):
        self.partial[0] = self.partial[0].replace(" 22 0", " 0 0")
        with self.assertRaisesRegex(ValueError, "unfinished gesture"):
            reader_wake.verify(self.partial, allow_partial=True)

    def test_reject_repeat_that_emits_a_second_press(self):
        fields = self.partial[2].split()
        fields[-1] = str(int(fields[-1]) | (3 << 16))
        self.partial[2] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "repeated scan"):
            reader_wake.verify(self.partial, allow_partial=True)

    def test_reject_timer_or_transfer_errors(self):
        for bit, reason in ((16, "timer state"), (256, "transfer")):
            rows = self.partial.copy()
            fields = rows[3].split()
            fields[-1] = str(int(fields[-1]) ^ bit)
            rows[3] = " ".join(fields)
            with self.assertRaisesRegex(ValueError, reason):
                reader_wake.verify(rows, allow_partial=True)

    def test_reject_truncated_serial_dump(self):
        for rows in (self.partial[:-1], self.partial[:2] + self.partial[3:]):
            with self.assertRaises(ValueError):
                reader_wake.verify(rows, allow_partial=True)
