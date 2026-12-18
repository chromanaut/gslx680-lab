from io import StringIO
from itertools import groupby
from pathlib import Path
import unittest
from unittest.mock import patch

import compact
from reports import unpack_point
from run import capture_compact
import view


EXAMPLES = Path(__file__).with_name("examples")


class CompactTests(unittest.TestCase):
    def test_report_limits(self):
        self.assertIsNone(unpack_point(0))
        self.assertEqual(unpack_point(0xffffffff), "bezel")
        self.assertEqual(unpack_point(32 << 16 | 32), (32, 32))
        self.assertEqual(unpack_point(608 << 16 | 864), (608, 864))
        for value in (31 << 16 | 32, 609 << 16 | 32, 32 << 16 | 31, 32 << 16 | 865):
            with self.assertRaisesRegex(ValueError, "outside"):
                unpack_point(value)

    def test_poll_checks(self):
        first = compact.parse_poll("< 00000052 00000000 5000 2150 1")
        for reply, reason in (
            ("< 00000053 00000000 10000 2166 5", "invalid compact record"),
            ("< 00000053 00000000 10000 2166", "invalid compact record"),
            ("< 00000051 00000000 10000 2166 1", "scan number"),
            ("< 00000052 ffffffff 10000 2166 1", "position changed"),
            ("< 00000053 00000000 10000 0 1", "timing"),
            ("< 00000053 00000000 7000 2166 1", "timing"),
        ):
            with self.subTest(reply=reply), self.assertRaisesRegex(ValueError, reason):
                compact.parse_poll(reply, first)
        with self.assertRaisesRegex(ValueError, "distinct"):
            compact.summarize([first, compact.parse_poll("< 00000052 00000000 10000 2166 1", first)])

    def test_capture(self):
        replies = ["< 00000056 00000000 5000 2166 1", "< 00000056 00000000 8000 2166 1",
                   "< 00000057 ffffffff 13000 4331 2"]
        with (patch("run.check", side_effect=[86, 97]) as check, patch("run.command", side_effect=replies) as cmd,
              patch("run.time.monotonic", side_effect=[0, 0, .1, .2, .3, .4, 6]),
              patch("sys.stdout", new=StringIO()) as output):
            log = StringIO()
            capture_compact(None, log, 6)
        self.assertEqual([c.args[1:] for c in check.call_args_list], [(">", "47534c37"), ("S", "47534c37")])
        self.assertEqual([c.args[1] for c in cmd.call_args_list], ["<"] * 3)
        self.assertEqual(log.getvalue().splitlines(), replies)
        self.assertIn("3 polls, 2 distinct scans, 1 repeated, 0 missed", output.getvalue())

    def test_idle_comparison(self):
        polls = compact.load(EXAMPLES / "compact-idle.log.gz")
        self.assertTrue(all(p.point is None for p in polls))
        self.assertIn("3378 polls, 542 distinct scans, 2836 repeated, 0 missed", compact.summarize(polls))
        rows = view.load(EXAMPLES / "diagnostic-idle.log.gz")
        self.assertTrue(all(r[4] is None for r in rows))
        self.assertEqual((len(rows), rows[0][1], rows[-1][1]), (158, 87, 625))
        self.assertEqual(round((len(rows) - 1) / (rows[-1][0] - rows[0][0]), 2), 15.76)

    def test_active_recording(self):
        polls = compact.load(EXAMPLES / "compact.log.gz")
        scans = compact.distinct(polls)
        self.assertEqual((len(polls), len(scans)), (20110, 3244))
        self.assertEqual([p.scan for p in scans], [n for n in range(86, 3331) if n != 3192])
        before, after = next((a, b) for a, b in zip(polls, polls[1:]) if b.scan > a.scan + 1)
        self.assertEqual((before.point, after.point), (None, None))
        self.assertEqual(after.end_us - after.duration_us - before.end_us, 19153)
        contacts = [list(group) for active, group in groupby(scans, lambda p: p.point is not None) if active]
        self.assertEqual([len(g) for g in contacts], [105, 147, 194, 174])
        self.assertEqual((contacts[2][0].point[0], contacts[2][-1].point[0]), (32, 608))
        self.assertTrue(all(p.point == "bezel" for p in contacts[3]))
        stats = compact.summarize(polls)
        self.assertIn("54.06 distinct reports/s, 446 screen, 174 bezel, 2624 clear", stats)
        self.assertIn("median 2166  p95 4331  max 4340  retried 1199", stats)
        self.assertIn("77.0%, longest pause between polls 19153 us", stats)
