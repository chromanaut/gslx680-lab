from dataclasses import replace
import unittest

from lab import held
from lab.paths import EXAMPLES
from lab.neighborhood import support


def header():
    return "n 0" + " 00001f40" * 82


def row(scan, word=0, status=0):
    return f") {scan} {scan} 00000000 {status:08x} {word:08x}" + " 00000000" * 20


class NeighborhoodTests(unittest.TestCase):
    def test_four_rows_and_home(self):
        start = held.Start(header(), tag="n")
        self.assertEqual(start.channels, (*range(50, 90), 140))
        self.assertEqual(start.rule.bezel, 40)
        self.assertEqual(start.frame(row(17, 12, 12)).samples, (12,) + (0,) * 40)
        with self.assertRaisesRegex(ValueError, "below recorded"):
            start.frame(row(18, 1))

    def test_reject_short_rows_and_skips(self):
        start = held.Start(header(), tag="n")
        with self.assertRaisesRegex(ValueError, "invalid held frame"):
            start.frame(row(17)[:-90])
        with self.assertRaisesRegex(ValueError, "missed or stale"):
            start.frame(row(18))

    def test_no_invented_neighbors(self):
        start = held.Start(header(), tag="n")
        for i in (7, 10, 39):
            start.offsets[0][i] = 500
            self.assertIn("incomplete neighborhood", support(start, []))
            start.offsets[0][i] = 0

    def test_distinguish_original_and_other_neighbors(self):
        start = held.Start(header(), tag="n")
        start.offsets[0][17] = 500
        frame = start.frame(row(17))
        start.groups = ({67: 400, 63: 250}, {}, False)
        start.rule.state = 100
        start.rule.shift[17] = 400
        start.rule.shift[13] = 250
        values = [0] * 41
        values[13] = -219
        values[22] = values[27] = 32
        hold = replace(frame, scan=120, samples=tuple(values), peak=400)
        self.assertIn("one original 0, two of eight 1", support(start, [hold]))
        values[22] = 180
        hold = replace(hold, samples=tuple(values))
        self.assertIn("0 sole corrected scans", support(start, [hold]))

    def test_idle_recordings(self):
        for suffix, count in (("-edge", 29), ("", 30)):
            path = EXAMPLES / f"neighborhood-idle-a4{suffix}.log.gz"
            self.assertEqual(held.replay(path, lambda _: None), f"neighborhood idle  {count}/30 clean trials")

    def test_gesture_recordings(self):
        for suffix, partial in (("", 5), ("-higher", 4)):
            messages = []
            path = EXAMPLES / f"neighborhood-touch-a4{suffix}.log.gz"
            result = held.replay(path, messages.append)
            self.assertEqual(result, "neighborhood touch  5/6 clean retaps, 3/6 complete holds")
            self.assertEqual(sum("incomplete neighborhood" in m for m in messages), partial)
            if suffix:
                self.assertTrue(any("14 sole corrected scans, one original 13, two of eight 13" in m
                                    for m in messages))
                self.assertTrue(any("scan 479, screen 196, strongest neighbor 10" in m for m in messages))
            else:
                self.assertTrue(any("gap 5, correction 149" in m and "contacts 0" in m for m in messages))
