from collections import Counter
import gzip
from io import StringIO
from itertools import groupby, pairwise
from pathlib import Path
from statistics import median
import struct
import unittest
from unittest.mock import patch

from peaks import groups, screen
from reports import decode_peaks
from run import capture_coordinates
from view import load


EXAMPLES = Path(__file__).with_name("examples")


def record(channels, packed):
    """An independent bezel report above all screen peaks."""
    d = [0] * 141
    for i, value in channels.items():
        d[i] = value
    d[140] = 1000
    raw = struct.pack("<142h", *d, 0)
    words = (65, 0xffffffff, sum(d), *struct.unpack("<71I", raw), packed, 48000)
    return '"' + ''.join(f" {w:08x}" for w in words)


class LivePeakTests(unittest.TestCase):
    def test_lite(self):
        idle = load(EXAMPLES / "peaks-idle.log.gz")
        self.assertEqual(len(idle), 192)
        self.assertTrue(all(not r[2]["channels"] and r[4] is None for r in idle))
        rows = load(EXAMPLES / "peaks-touch.log.gz")
        self.assertEqual(len(rows), 815)
        runs = [(n, len(list(g))) for n, g in groupby(rows, lambda r: len(r[2]["channels"])) if n]
        self.assertEqual(runs, [(1, 47), (1, 11), (2, 366), (1, 120)])
        pairs = [r for r in rows if len(r[2]["channels"]) == 2]
        self.assertEqual(Counter(screen(r[-1])[0] for r in pairs), {1: 119, 2: 247})
        strongest_left = [a[0] < b[0] for _, (a, b) in (screen(r[-1]) for r in pairs)]
        self.assertEqual(sum(a != b for a, b in pairwise(strongest_left)), 12)
        self.assertEqual(median(r[2]["polls"] for r in pairs), 17680)
        tie = next(r for r in rows if r[1] == 1739)
        self.assertEqual(tie[2]["channels"], [63, 66])
        self.assertEqual((tie[-1][63], tie[-1][66]), (650, 650))
        self.assertEqual(sum(len(g) > 1 for r in rows for g in groups(r[-1], equal=True)), 9)

    def test_packed_channels(self):
        # A flat top in physical order 0, 5, 1, then a higher neighbor at 6.
        plateau = {0: 180, 5: 180, 1: 180}
        self.assertEqual(decode_peaks(record(plateau, 0x01ff00), 0)[3], [0])
        self.assertEqual(decode_peaks(record({**plateau, 6: 181}, 0x01f900), 0)[3], [6])
        # Preserve the full count when only the two strongest channels fit.
        reply = record({0: 180, 60: 250, 139: 400}, 0x0374c3)
        self.assertEqual(decode_peaks(reply, 0)[3:], ([139, 60], 17536))
        for bad in (0x0274c3, 0x03c374, 0x0374ff):
            with self.assertRaisesRegex(ValueError, "reported"):
                decode_peaks(reply.replace("000374c3", f"{bad:08x}"), 0)
        for remaining in ("00000000", "00010000", "ffffffff"):
            with self.assertRaisesRegex(ValueError, "poll count"):
                decode_peaks(reply[:-8] + remaining, 0)
        with self.assertRaisesRegex(ValueError, "invalid"):
            decode_peaks(reply[:-1], 0)
        with self.assertRaisesRegex(ValueError, "stale"):
            decode_peaks(reply, 65)

    def test_capture_reads_previous_slot(self):
        with gzip.open(EXAMPLES / "peaks-idle.log.gz", "rt") as log:
            line = next(log).strip().split(" ", 1)[1]
        output = StringIO()
        output.name = "capture.log"
        with (patch("run.command", return_value=line),
              patch("run.check", side_effect=[86, 88]) as check,
              patch("run.time.monotonic", side_effect=[0, 0, .06, 6]),
              patch("sys.stdout", new=StringIO())):
            capture_coordinates(None, output, 6, peaks=True)
        self.assertEqual([c.args[1:] for c in check.call_args_list], [('"', "47534c41"), ("S", "47534c41")])
        self.assertEqual(output.getvalue(), f"0.0600 {line}\n")
