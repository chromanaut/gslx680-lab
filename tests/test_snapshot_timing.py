"""Experiment 163. Exercise both lengths of the Lite snapshot protocol."""

import gzip
from io import BytesIO
import unittest

import run
from lab import held, snapshot_probe, snapshot_timing
from lab.baseline import starts
from lab.paths import EXAMPLES


LOG = EXAMPLES / "snapshot-replay-a4lite.log.gz"


class SnapshotTimingTests(unittest.TestCase):
    def test_bridge_and_waits(self):
        with gzip.open(LOG, "rb") as log:
            mode = log.readline().decode().strip()
            port = BytesIO(log.read())
        commands, output = [], []

        def read(op):
            commands.append(op)
            return run.read_grid_reply(port).decode().strip()

        held.experiment(mode, read, output.append)
        expected = []
        for i in range(9):
            expected.append("\x0a" + chr(ord("T") + i))
            expected.extend([")"] * (39 if i < 8 else 17))
        self.assertEqual(commands, expected)
        self.assertEqual(port.read(), b"end\n")
        self.assertIn("copy 59 scans, minimum 17808, median 17824 polls", output)
        self.assertIn("non-copy 261 scans, minimum 12529, median 17857 polls", output)
        self.assertIn("56 identical quiet pairs, median copy cost 34.5 polls (range 23 to 43)", output)

    def test_same_decisions_as_margin_control(self):
        trials = list(starts("snapshot-replay-a4lite"))
        control = list(starts("snapshot-control-a4lite"))
        self.assertEqual([len(fs) for _, fs in trials], [38] * 8 + [16])
        for (start, frames), (old, original) in zip(trials[:8], control, strict=True):
            self.assertEqual(start.groups, old.groups)
            self.assertEqual(start.decision, old.decision)
            for a, b in zip(frames[:14], original, strict=True):
                self.assertEqual((a.samples, a.snapshot), (b.samples, b.snapshot))
        self.assertEqual(min(f.polls for _, fs in control for f in fs), 12534)

    def test_stale_swapped_or_missing_words_fail(self):
        with gzip.open(LOG, "rt") as log:
            replies = [line.split() for line in log if line.startswith("R ")]
        self.assertEqual(len(replies), 9)
        rows = dict(snapshot_probe.timing_cases())
        trace = list(snapshot_probe.states(rows["distinct grids"]))
        words = replies[-1]
        self.assertEqual(replies[0][5:145], ["a5a5a5a5"] * 140)
        self.assertNotEqual(words[5:75], words[75:145])
        swapped = words[:5] + words[75:145] + words[5:75] + words[145:]
        for bad in (swapped, words[:-1], replies[0]):
            with self.assertRaisesRegex(ValueError, "snapshot"):
                snapshot_timing.readback(" ".join(bad), trace)
        for i in (1, 2, 3, 4, 5, 144, 145, -1):
            bad = words.copy()
            bad[i] = "deadbeef"
            with self.subTest(word=i), self.assertRaisesRegex(ValueError, "snapshot"):
                snapshot_timing.readback(" ".join(bad), trace)
