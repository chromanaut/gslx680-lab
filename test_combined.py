import gzip
from pathlib import Path
import unittest

import held
from recovery import CLOSED, Recovery


EXAMPLES = Path(__file__).with_name("examples")


class CombinedTests(unittest.TestCase):
    def test_single_electrode_exception(self):
        for channel in (0, 19, 20):
            rule = Recovery(21, stable=5, window=1024, join=True, bezel=20)
            samples = [0] * 21
            samples[channel] = -700
            for scan in range(65, 70):
                self.assertEqual(rule.state, 0)
                rule.step(scan, samples)
            self.assertEqual(rule.state, 69 if channel == 20 else 0)
            self.assertEqual(rule.shift[channel], 636 if channel == 20 else 0)

    def test_trace_requires_bezel_for_singleton(self):
        self.assertEqual(held.lift_groups("1 2 008c027c 004200c8", separate=True),
                         ({140: 636}, {66: 200}, False))
        for trace, separate in (("1 1 008c027c", False), ("1 1 0042027c", True)):
            with self.assertRaises(ValueError):
                held.lift_groups(trace, separate=separate)

    def test_home_closes_search_when_screen_is_clear(self):
        start = held.Start("P 0" + " 00008000" * 42, tag="P")
        row = ") 65 65 80000000 ffff0000" + " 00000000" * 10 + " 000000b4"
        frame = start.frame(row)
        self.assertTrue(frame.home)
        self.assertEqual(frame.point, "bezel")
        self.assertEqual(start.rule.state, CLOSED)

    def test_reject_inconsistent_combined_report(self):
        for point, peak, bezel in ((0, 0, 180), (0x80000000, 0, 179), (0x80000000, 180, 180),
                                   (0x814001c0, 0, 180), (0x80000000, 0, 0x100b4)):
            start = held.Start("P 0" + " 00008000" * 42, tag="P")
            row = f") 65 65 {point:08x} ffff{peak:04x}" + " 00000000" * 10 + f" {bezel:08x}"
            with self.assertRaises(ValueError):
                start.frame(row)

    def test_cancelled_home_fails_the_trial(self):
        # Preserve the real signal and flag, but put one overlapping point at
        # the bottom edge. The report sequence alone would still look clean.
        with gzip.open(EXAMPLES / "combined-touch.log.gz", "rt") as log:
            mode = log.readline().strip()
            rows = log.read().splitlines()
        for i, row in enumerate(rows):
            fields = row.split()
            if fields[0] == ")" and fields[1] == "576" and int(fields[3], 16) > 0x80000000:
                fields[3] = "81400360"
                rows[i] = " ".join(fields)
                break
        else:
            self.fail("missing first combined report")
        replies = iter(rows)
        messages = []
        result = held.experiment(mode, lambda op: next(replies), messages.append)
        self.assertIn("Home cancelled at scan 759", messages)
        self.assertEqual(result, "combined recovery touch  1/2 clean trials")

    def test_combined_recordings(self):
        messages = []
        result = held.replay(EXAMPLES / "combined-idle.log.gz", messages.append)
        self.assertEqual(messages[0], "Idle reference stayed clear through scan 1089")
        self.assertEqual(result, "combined recovery idle  30/30 clean trials")
        messages.clear()
        result = held.replay(EXAMPLES / "combined-touch.log.gz", messages.append)
        self.assertEqual(result, "combined recovery touch  2/2 clean trials")
        self.assertEqual([m for m in messages if m.startswith(("Return peak", "Home at"))], [
            "Return peak 38 before correction, 742 after", "Home at scan 759",
            "Return peak 70 before correction, 545 after", "Home at scan 889",
        ])
        self.assertEqual([m for m in messages if m.startswith("Startup")], [
            "Startup on Home, correction 186, shifts {140: 704}, both 183 scans, clean",
            "Startup on the center, correction 190, shifts {62: 266, 67: 228, 72: 475, 77: 481}, both 184 scans, clean",
        ])

    def test_lite_recordings(self):
        messages = []
        idle = held.replay(EXAMPLES / "lite-combined-idle.log.gz", messages.append)
        self.assertEqual(idle, "combined recovery idle  30/30 clean trials")
        self.assertEqual(messages[0], "Idle reference stayed clear through scan 1089")
        messages.clear()
        original = held.replay(EXAMPLES / "lite-combined-touch.log.gz", messages.append, compare=True)
        self.assertEqual(original, "combined recovery touch  1/2 clean trials")
        self.assertIn("Return peak 32 before correction, 855 after", messages)
        self.assertIn("Home at scan 828", messages)
        self.assertIn("Bottom row during bezel hold, 154 scans, screen peaks 180–212", messages)
        self.assertIn("Home cancelled at scan 923", messages)
        self.assertIn("Edge model  154 points suppressed, 1 Home, 0 cancelled", messages)

        messages.clear()
        retry = held.replay(EXAMPLES / "lite-combined-center.log.gz", messages.append, compare=True)
        self.assertEqual(retry, "combined recovery touch  1/1 clean trials")
        self.assertIn("Return peak 559 before correction, 740 after", messages)
        self.assertIn("Home at scan 983", messages)
        self.assertIn("Edge model  0 points suppressed, 1 Home, 0 cancelled", messages)

    def test_lite_placement(self):
        messages = []
        result = held.replay(EXAMPLES / "lite-combined-boundary.log.gz", messages.append, compare=True)
        self.assertEqual(result, "combined edge  2 Home, 9 cancelled")
        self.assertEqual(messages[1:-1], [
            "368–624  257 bezel, 0 screen, 0 both",
            "825–1104  277 bezel, 280 screen, 277 both, screen peaks during overlap 486–645",
            "1347–1593  0 bezel, 247 screen, 0 both",
            "1826–2078  253 bezel, 0 screen, 0 both",
            "2320–2552  198 bezel, 233 screen, 198 both, screen peaks during overlap 368–704",
            "2799–3048  0 bezel, 250 screen, 0 both",
        ])
        self.assertEqual(messages[-1], "Edge model  0 points suppressed, 2 Home, 9 cancelled")
