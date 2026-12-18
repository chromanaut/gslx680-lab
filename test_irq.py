from io import StringIO
from itertools import groupby
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import irq
from run import capture_irq


EXAMPLES = Path(__file__).with_name("examples")


class IrqTests(unittest.TestCase):
    def test_capture(self):
        for mode, op in (("touch", "]"), ("control", ">"), ("periodic", "["), ("oem", "O")):
            signature = "5a5a5a5a" if mode == "oem" else "47534c37"
            reply = "^ 200 300 1 1 00000058 00000000 190:1 290:0"
            with (patch("run.check", side_effect=[86, 100]) as check, patch("run.command", return_value=reply) as cmd,
                  patch("run.time.monotonic", side_effect=[0, 1, 3, 6] if mode in ("touch", "oem") else [0, 1, 6]),
                  patch("sys.stdout", new=StringIO()) as out):
                log = StringIO()
                capture_irq(None, log, mode, 6)
            self.assertEqual([c.args[1:] for c in check.call_args_list], [(op, signature), ("S", signature)])
            self.assertEqual(cmd.call_args.args[1], "^")
            self.assertEqual(log.getvalue().splitlines(), [mode, reply])
            self.assertEqual("Touch now" in out.getvalue(), mode in ("touch", "oem"))

    def test_ambiguous_edges(self):
        samples = [irq.parse(line) for line in (
            "^ 20 30 1 0 00000000 ffffffff 10:1",
            "^ 40 50 0 1 00000057 00000000 35:0 45:1",
            "^ 90 99 1 1 00000058 00000000 65:1 75:0 85:1",
        )]
        self.assertEqual(samples[0].state("touch"), "unstable")
        self.assertIsNone(samples[1].rise())
        self.assertIsNone(samples[2].rise())
        summary = irq.summarize("touch", samples)
        self.assertIn("4 rising, 2 falling, 2 complete pulses", summary)
        self.assertIn("min 10  median 17.5  max 25", summary)
        self.assertNotIn("Rise to read", summary)

    def test_reject_bad_captures(self):
        first = "touch\n^ 20 30 1 1 00000058 00000000 15:1\n"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.log"
            for row in ("^ 31 41 2 1 00000059 00000000", "^ 31 41 0 5 00000059 00000000",
                        "^ 29 31 0 1 00000059 00000000", "^ 31 41 0 1 00000059 00000000 12:0",
                        "^ 31 41 0 1 00000057 00000000", "^ 31 41 0 1 00000058 ffffffff"):
                path.write_text(first + row)
                with self.subTest(row=row), self.assertRaises(ValueError):
                    irq.load(path)

    def replay(self, mode):
        name, samples = irq.load(EXAMPLES / f"irq-{mode}.log.gz")
        self.assertEqual(name, mode)
        for s in samples:
            self.assertTrue(s.attempts)
            if s.edges:
                self.assertEqual([level for t, level in s.edges], [1, 0])
                self.assertIsNotNone(s.rise())
            else:
                self.assertEqual((s.level, s.state(mode)), (0, "clear"))
        return [s for s in samples if s.edges]

    def test_controls(self):
        self.assertEqual(self.replay("control"), [])
        pulses = self.replay("periodic")
        self.assertEqual([s.header for s in pulses], list(range(88, 521, 8)))
        self.assertTrue(all(s.state("periodic") == "clear" for s in pulses))

    def test_oem(self):
        pulses = self.replay("oem")
        groups = [(k, len(list(g))) for k, g in groupby(pulses, lambda s: s.state("oem"))]
        self.assertEqual(groups, [("screen", 150), ("clear", 5), ("screen", 209), ("clear", 5),
                                  ("key", 170), ("clear", 5)])
        self.assertEqual(sum((s.header & 255) == 2 for s in pulses), 37)
        self.assertTrue(pulses[-1].word)  # stale first point on release

    def test_touch(self):
        pulses = self.replay("touch")
        groups = [(k, len(list(g))) for k, g in groupby(pulses, lambda s: s.state("touch"))]
        self.assertEqual(groups, [("screen", 116), ("clear", 1), ("screen", 179), ("clear", 1),
                                  ("bezel", 142), ("clear", 1)])
        for a, b in zip(pulses, pulses[1:]):
            if a.word:
                self.assertEqual(b.header, a.header + 1)
        self.assertEqual([(s.header, s.start - s.rise()) for s in pulses if not s.level], [(2131, 11558)])
        self.assertIn("median 1018", irq.summarize("touch", pulses))
