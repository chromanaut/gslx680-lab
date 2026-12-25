"""Experiment 155. Replay the Lite's paused lift timing and correction traces."""

import gzip
from io import BytesIO
from statistics import median
import unittest

import run
from lab import budget, held
from lab.baseline import starts_from_log
from lab.paths import EXAMPLES


LOG = EXAMPLES / "margin-replay-a4lite.log.gz"


class MarginTimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trials = list(starts_from_log(LOG, expected="margin-replay"))

    def test_decision_and_follow_up(self):
        starts = [start for start, _ in self.trials]
        self.assertEqual([s.decision for s in starts], [None] + [22] * 7)
        self.assertIsNone(starts[0].groups)
        dense = dict.fromkeys((52, 56, 57, 66, 67, 72, 76, 77), 98)
        self.assertEqual(starts[1].groups, ({62: 162} | dense, {}, False))
        self.assertEqual(starts[2].groups, ({139: 162, 124: 98, 129: 98, 134: 98}, {}, False))
        pair = {62: 366, 57: 98}
        self.assertEqual(starts[3].groups, (pair, {77: 162}, False))
        self.assertEqual(starts[4].groups, (pair, {}, True))
        self.assertEqual(starts[5].groups, (pair, {}, False))

    def test_time_remaining_and_release(self):
        remaining = []
        for i, (_, frames) in enumerate(self.trials):
            self.assertEqual([f.scan for f in frames], list(range(17, 31)))
            remaining.append(min(f.polls for f in frames[5:]))
            self.assertEqual(frames[-2].snapshot, (0, 0, 0x001d8000, int(i >= 5)))
            self.assertEqual(frames[-1].snapshot, (0, 0, 0x001e8000, 0))
        self.assertEqual(remaining, [17269, 17119, 17313, 17603, 17503, 16000, 15867, 12535])
        empty = median(budget.load(EXAMPLES / "budget-lite.log.gz")["empty"])
        self.assertEqual(round(100 * min(remaining) / empty, 1), 67.2)

    def test_bridge_commands(self):
        with gzip.open(LOG, "rb") as log:
            mode = log.readline().decode().strip()
            port = BytesIO(log.read())
        commands = []

        def read(op):
            commands.append(op)
            return run.read_grid_reply(port).decode().strip()

        held.experiment(mode, read, lambda _: None)
        self.assertEqual(commands, [op for i in range(8) for op in ["\x0a" + chr(33 + i)] + [")"] * 14])
        self.assertEqual(port.read(), b"end\n")

    def test_weak_trace_requires_a_strong_leader_then_sorted_weak_neighbors(self):
        def trace(*pairs, first=3):
            return f"{first} {len(pairs)} " + " ".join(f"{c:04x}{v:04x}" for c, v in pairs)

        leader, a, b = (62, 1518), (52, 98), (56, 161)
        valid = trace(leader, a, b)
        self.assertEqual(held.lift_groups(valid, paused_margin=True)[0], dict([leader, a, b]))
        with self.assertRaises(ValueError):
            held.lift_groups(valid)
        for bad in (trace(a, b, leader), trace(leader, b, a), trace(leader, a, (56, 162)),
                    trace(leader, a, b, first=2), trace(leader, a, (140, 98)),
                    trace((62, 1519), a, b), trace(leader, (52, 97), b)):
            with self.subTest(trace=bad), self.assertRaisesRegex(ValueError, "invalid correction groups"):
                held.lift_groups(bad, paused_margin=True)
