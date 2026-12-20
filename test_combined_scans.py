import gzip
from pathlib import Path
from statistics import median
import struct
import unittest

import combined
import dual
from recovery import Recovery


def recording(mode, device="a4"):
    path = Path(__file__).with_name("examples") / f"combined-{mode}-{device}.log.gz"
    with gzip.open(path, "rt", encoding="ascii") as log:
        if log.readline().strip() != mode:
            raise ValueError("wrong recording mode")
        return log.read().splitlines()


class CombinedScanTests(unittest.TestCase):
    def test_fixed_inputs_and_late_correction(self):
        pages = combined.input_pages()
        self.assertEqual(pages[::129], bytes(range(24, 64)))
        data = b"".join(pages[i+1:i+129] for i in range(0, len(pages), 129))
        self.assertEqual(data[18 * 284:], bytes(8))
        grids = list(combined.grids())
        for i, grid in enumerate(grids):
            self.assertEqual(struct.unpack_from("<142h", data, 284 * i), (*grid, 0))
        state = Recovery(141, stable=5, window=1024, join=True, bezel=140)
        for scan in range(65, 70):
            state.step(scan, grids[int(scan > 65)])
        self.assertEqual((state.state, state.shift[62], state.shift[63], state.shift[140]), (69, 0, 320, 320))
        state.step(70, grids[1])
        self.assertEqual(state.shift[62], 320)
        for grid, original in zip(grids[2:13], dual.fixtures()[:11], strict=True):
            self.assertEqual([d + s for d, s in zip(grid, state.shift, strict=True)], original)

    def test_recorded_scans_and_timing(self):
        for device, width in (("a4", 1010), ("a4lite", 1019)):
            idle, pulses, ends = combined.verify("idle", recording("idle", device))
            self.assertEqual(len(idle["idle"]), 134)
            self.assertFalse(pulses)
            groups, pulses, ends = combined.verify("replay", recording("replay", device))
            self.assertEqual(len(ends), 134)
            self.assertEqual((len(pulses), median(pulses)), (112, width))
            self.assertEqual({key: len(group) for key, group in groups.items()}, {
                "recovery": 6, "clear": 16, "1": 24, "2": 32, "Home": 8, "1+Home": 8,
                "2+Home": 8, "dense pair": 8, "plateau": 8, "cancel": 8, "release": 8,
            })
            self.assertEqual(min(map(min, groups.values())), 14057)

    def test_survivor_home_and_cancellation(self):
        reports = {scan: row[0] for scan, row in enumerate(combined.reference(), 65)}
        self.assertEqual(reports[77][0], [(1, (585, 462)), (2, (73, 492))])
        self.assertEqual(reports[78], ([(2, (73, 491))], False, False))
        self.assertEqual(reports[81], ([(1, (32, 864)), (2, (608, 32))], True, False))
        self.assertEqual(reports[84], ([], False, True))
        self.assertEqual(reports[85], ([], False, False))

    def test_bad_scan_slot_or_edge(self):
        for scan, index, value in (
            (69, 12, "00000000"),  # missing recovery
            (75, 16, "00000000"),  # missing second centroid
            (78, 5, "11950049"),   # ID 2 reassigned to 1
            (81, 7, "00000000"),   # missing Home
            (82, 10, "00000051"),  # previous slot
            (83, 14, "00010000"),  # no waiting
            (85, 2, "0"),          # lost release pulse
            (86, 2, "1"),          # extra pulse
        ):
            lines = recording("replay")
            fields = lines[scan - 65].split()
            self.assertNotEqual(fields[index], value)
            fields[index] = value
            lines[scan - 65] = " ".join(fields)
            with self.assertRaises(ValueError):
                combined.verify("replay", lines)
        with self.assertRaises(ValueError):
            combined.verify("idle", recording("idle")[:-1])
