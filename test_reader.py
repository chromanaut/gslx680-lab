from io import StringIO
from itertools import groupby
from pathlib import Path
import unittest
from unittest.mock import patch

import reader
from run import capture_reader


EXAMPLES = Path(__file__).with_name("examples")


class ReaderTests(unittest.TestCase):
    def test_capture(self):
        for mode in ("idle", "touch", "missing"):
            with (patch("run.check", side_effect=[86, 105]) as check,
                  patch("run.command", side_effect=["& 1000 501000", "& 502000 1002000"]) as cmd,
                  patch("run.time.monotonic", side_effect=[0, 3, 6]),
                  patch("sys.stdout", new=StringIO()) as out):
                log = StringIO()
                capture_reader(None, log, mode, 6)
            self.assertEqual([c.args[1] for c in check.call_args_list], ["}" if mode == "missing" else "]", "S"])
            self.assertEqual([c.args[1] for c in cmd.call_args_list], ["&", "&"])
            self.assertEqual(log.getvalue().splitlines(), [mode, "& 1000 501000", "& 502000 1002000"])
            self.assertEqual("Touch now" in out.getvalue(), mode == "touch")

    def test_deadline(self):
        down = reader.parse("& 100 95 < 00000060 ffffffff 2300 2166 1")
        self.assertTrue(down.active)
        for bad in ("& 120 400", "& 3000 503000", "& 3000 0 < 00000061 00000000 22000 2166 1",
                    "& 3000 6000 < 00000061 00000000 7000 2166 1", "& 3000"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                reader.parse(bad, down)
        held = reader.parse("& 3100 0 < 00000062 ffffffff 35000 2166 1", down)
        self.assertTrue(held.active)
        clear = reader.parse("& 36000 0 < 00000064 00000000 68000 2166 1", held)
        self.assertFalse(clear.active)
        with self.assertRaisesRegex(ValueError, "timeout"):
            reader.parse("& 69000 0 < 00000066 00000000 101000 2166 1", clear)

    def replay(self, mode):
        name, events = reader.load(EXAMPLES / f"reader-{mode}.log.gz")
        self.assertEqual(name, mode)
        self.assertFalse(events[-1].active)
        return events

    def test_idle(self):
        events = self.replay("idle")
        self.assertTrue(all(not e.poll for e in events))
        self.assertGreaterEqual(events[-1].end - events[0].request, 10_000_000)

    def test_idle_30_minutes(self):
        mode, events = reader.load(EXAMPLES / "reader-idle-30m.log.gz")
        self.assertEqual(mode, "idle")
        self.assertTrue(all(not e.rise and not e.poll for e in events))
        self.assertGreaterEqual(events[-1].end - events[0].request, 1_800_000_000)

    def test_missing(self):
        events = self.replay("missing")
        reads = [e for e in events if e.poll]
        self.assertEqual([e.poll.scan for e in reads], [n + i for n in range(96, 1153, 32) for i in range(5)])
        for event in reads:
            contact = event.poll.scan % 32 < 4
            self.assertEqual(event.poll.point, (320, 448) if contact else None)
            self.assertEqual(bool(event.rise), contact)
        stats = reader.summarize("missing", events)
        self.assertIn("34 releases, 34 by timeout", stats)
        self.assertIn("max 32874", stats)

    def test_touch(self):
        events = self.replay("touch")
        polls = [e.poll for e in events if e.poll]
        groups = [list(g) for active, g in groupby(polls, lambda p: p.point is not None) if active]
        self.assertEqual([len(g) for g in groups], [102, 164, 93])
        self.assertEqual((groups[1][0].point[0], groups[1][-1].point[0]), (32, 608))
        self.assertTrue(all(p.point == "bezel" for p in groups[2]))
        self.assertTrue(all(p.attempts == 1 for p in polls))
        stats = reader.summarize("touch", events)
        self.assertIn("362 rising edges, 0 timeout reads, 3 releases, 0 by timeout", stats)
        self.assertIn("0 skipped scans during contact", stats)
        self.assertIn("median 33  max 41", stats)
