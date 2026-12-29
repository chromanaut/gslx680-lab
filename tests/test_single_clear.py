"""Experiment 190. Retain both contacts when a single clear can be read."""

from dataclasses import replace
import unittest
from unittest.mock import Mock

import run
from lab import confirmed_retry, delivery
from lab.paths import EXAMPLES


class SingleClearTests(unittest.TestCase):
    def test_wire_commands(self):
        port = Mock()
        port.readline.return_value = b"B 1 47534c63 17\n"
        for mode, expected in (("single-clear", b"\x90"), ("single-clear-missing", b"\x91")):
            run.command(port, chr(delivery.COMMANDS[mode]))
            port.write.assert_called_with(expected)

    def test_candidate_sequence(self):
        frames = list(confirmed_retry.predictions(delivery.single_grids()))
        self.assertEqual(len(frames), 520)
        for scan, out in enumerate(frames, 17):
            step = (scan - 25) % 8
            press = scan >= 25 and step in (0, 1, 2, 4)
            points = [(1, (288, 544))] if press else []
            self.assertEqual(out.report, (points, False, False))
            self.assertEqual(out.pulse, scan >= 25 and step < 6)

    def test_lost_clear_and_late_final(self):
        rows = []
        for pair in range(64):
            for step in (0, 1, 2, 4, 6):
                clear = step == 6
                rows.append(delivery.Event(0 if clear else 1, 2, 3, 25 + pair * 8 + step,
                                           [] if clear else [(1, (288, 544))], False, False, 0))
        delivery.check_single(rows, True)
        self.assertIn("joined 64, final clears on first scan 0/64", delivery.single_summary(rows)[0])
        with self.assertRaises(ValueError):
            delivery.check_single(rows, False)
        for bad in (rows[1:], rows[:-1], rows + rows[-1:], [replace(rows[0], scan=24)] + rows[1:]):
            with self.assertRaises(ValueError):
                delivery.check_single(bad, True)

    def test_lite_recordings(self):
        for mode, timeouts, minimum in (("single-clear", 0, 16501), ("single-clear-missing", 128, 2081)):
            path = EXAMPLES / f"delivery-{mode}-a4lite.log.gz"
            label, rows = delivery.read_capture(path)
            self.assertEqual(label, mode)
            self.assertEqual(len(rows), 384)
            self.assertEqual(sum(not r.rise for r in rows), timeouts)
            self.assertEqual(sum(r.retries for r in rows), 0)
            self.assertEqual([r.scan for r in rows], [25 + pair * 8 + step for pair in range(64)
                                                      for step in range(6)])
            self.assertEqual(min(rows[i+1].rise - rows[i].end for i in range(3, len(rows), 6)), minimum)
            self.assertIn("separate 64/64, joined 0, final clears on first scan 64/64", delivery.replay(path))
