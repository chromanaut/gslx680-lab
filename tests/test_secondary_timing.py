"""Replay the Lite timing capture and exercise the recorder’s failure paths."""

import gzip
from io import BytesIO
from statistics import median
import unittest

import run
from lab import budget, held
from lab.baseline import starts_from_log
from lab.paths import EXAMPLES


LOG = EXAMPLES / "secondary-replay-a4lite.log.gz"


class SecondaryTimingTests(unittest.TestCase):
    def test_lite_scan_budget(self):
        trials = list(starts_from_log(LOG, expected="secondary-replay"))
        self.assertEqual(len(trials), 8)
        minima = []
        for start, frames in trials:
            self.assertEqual(start.decision, 22)
            self.assertEqual([f.scan for f in frames], list(range(17, 31)))
            minima.append(min(f.polls for f in frames[6:12]))
            # Every active sequence ends with a single release pulse, even
            # when the final report cancelled the screen contacts.
            release, clear = frames[-2:]
            self.assertEqual(release.snapshot, (0, 0, 0x001d8000, 1))
            self.assertEqual(clear.snapshot, (0, 0, 0x001e8000, 0))
        self.assertEqual(minima, [15999, 15865, 15640, 15911, 15871, 15873, 14928, 12534])
        empty = median(budget.load(EXAMPLES / "budget-lite.log.gz")["empty"])
        self.assertEqual(round(100 * min(minima) / empty, 1), 67.2)

    def test_selections_and_scan_counts(self):
        with gzip.open(LOG, "rb") as log:
            mode = log.readline().decode().strip()
            data = log.read()
        self.assertLess(max(len(s) for s in data.splitlines() if s.startswith(b")")), 832)
        port = BytesIO(data)
        commands = []

        def read(op):
            commands.append(op)
            return run.read_grid_reply(port).decode().strip()

        messages = []
        held.experiment(mode, read, messages.append)
        self.assertEqual(commands, [op for i in range(8) for op in [f"\x0a{i}"] + [")"] * 14])
        self.assertEqual(len(messages), 8)
        self.assertEqual(port.read(), b"end\n")

    def test_bad_slot_or_timing_fails(self):
        with gzip.open(LOG, "rt", encoding="ascii") as log:
            mode = next(log).strip()
            replies = log.read().splitlines()
        for scan, field, value, error in (
            (24, -4, "00000000", "tracking or pulse"),
            (24, -2, "00188000", "tracking or pulse"),
            (29, -1, "00000000", "tracking or pulse"),
            (29, 5, "00000000", "incomplete scan timing"),
        ):
            with self.subTest(scan=scan, field=field):
                records = iter(replies)

                def read(op):
                    line = next(records)
                    if line.startswith(f") {scan} "):
                        words = line.split()
                        words[field] = value
                        return " ".join(words)
                    return line

                with self.assertRaisesRegex(ValueError, error):
                    held.experiment(mode, read, lambda _: None)
