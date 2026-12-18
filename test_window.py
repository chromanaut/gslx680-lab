from contextlib import redirect_stdout
import gzip
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import held
from recovery import CLOSED, Recovery
from run import capture_held


EXAMPLES = Path(__file__).with_name("examples")
RECORDING = EXAMPLES / "recovery-window.log.gz"


class WindowTests(unittest.TestCase):
    def test_recording(self):
        messages = []
        result = held.replay(RECORDING, messages.append, compare=True)
        expected = [(5, 2), (5, 2), (6, 2), (5, 3), (6, 3)]
        for line, (quick, long) in zip(result.splitlines(), expected, strict=True):
            self.assertIn(f"{quick}/6 quick, {long}/3 long clean trials, 0 unresolved", line)
        rows = [m for m in messages if m.startswith("First clear")]
        self.assertEqual(len(rows), 9)
        self.assertTrue(all("early reports 0" in m for m in rows))
        self.assertEqual([i for i, row in enumerate(rows, 1) if row.endswith("failed")], [5, 7])
        self.assertIn("tap scans 173-176, gap 7, correction 184", rows[4])
        self.assertIn("reference peak 754, controller peak 170", rows[4])
        self.assertIn("tap scans 876-880, gap 126, correction closed at 577", rows[6])
        self.assertIn("reference peak 734, controller peak 168", rows[6])
        with self.assertRaisesRegex(ValueError, "recover-window"):
            held.replay(EXAMPLES / "recovery-touch.log.gz", compare=True)

    def test_capture(self):
        lines = gzip.decompress(RECORDING.read_bytes()).decode("ascii").splitlines()
        log = StringIO()
        with (patch("run.command", side_effect=lines[1:-1]) as cmd, redirect_stdout(StringIO()) as out):
            capture_held(None, log, "recover-window")
        self.assertEqual(log.getvalue().splitlines(), lines)
        self.assertEqual([call.args[1] for call in cmd.call_args_list], [line[0] for line in lines[1:-1]])
        self.assertEqual(out.getvalue().splitlines().count("Again"), 6)
        self.assertEqual(out.getvalue().splitlines().count("Lift"), 3)
        self.assertEqual(out.getvalue().splitlines().count("Tap the same spot once"), 3)

    def test_no_distinct_retap(self):
        start = Mock()
        start.frame.side_effect = [Mock(down=True)] * 24 + [Mock(down=False)] * 217
        messages = []
        self.assertIsNone(held.window_trial(start, lambda op: "", messages.append, False))
        self.assertIn("Unresolved", messages[-1])

    def test_last_eligible_scan(self):
        for stable, window in ((8, 512), (6, 512), (8, 1024), (6, 1024)):
            last = 64 + window
            for offset in (0, 1):
                rule = Recovery(2, stable=stable, window=window)
                for scan in range(65, last + 1 + offset):
                    value = -600 if scan > last - stable + offset else 0
                    peak = rule.step(scan, [value, value])
                    self.assertLess(peak, 180)
                self.assertEqual(rule.state, CLOSED if offset else last)
                self.assertEqual(rule.step(last + 1 + offset, [0, 0]), 0 if offset else 536)
