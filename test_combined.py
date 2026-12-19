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

    def test_combined_recordings(self):
        messages = []
        result = held.replay(EXAMPLES / "combined-idle.log.gz", messages.append)
        self.assertEqual(messages[0], "Idle reference stayed clear through scan 1089")
        self.assertEqual(result, "combined recovery idle  30/30 clean trials")
        messages.clear()
        result = held.replay(EXAMPLES / "combined-touch.log.gz", messages.append)
        self.assertEqual(result, "combined recovery touch  2/2 clean trials")
        self.assertEqual([m for m in messages if m.startswith("Startup")], [
            "Startup on Home, correction 186, shifts {140: 704}, both 183 scans, clean",
            "Startup on the center, correction 190, shifts {62: 266, 67: 228, 72: 475, 77: 481}, both 184 scans, clean",
        ])
