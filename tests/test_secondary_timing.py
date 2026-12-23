"""Exercise the timing recorder offline, including its failure paths."""

from functools import partial
from io import BytesIO
import struct
import unittest

import run
from lab import held, peak_support, secondary_probe
from lab.rise_tracking import predictions
from lab.single_recovery import Single


def replies():
    """Synthetic serial records. The wait counter is a placeholder."""
    for _, rows in secondary_probe.timing_cases():
        yield "w 0" + " 00000000" * 282
        model = Single(tuple(range(141)), 16)
        frames = predictions(rows, recovered_points=partial(peak_support.select, "Separate"))
        for scan, row in enumerate(rows, 17):
            expected = next(frames)
            result = model.report(scan, row)
            x, y = result.position or (0, 0)
            point = result.home << 31 | x << 16 | y
            grid = struct.unpack("<71I", struct.pack("<142h", *row, 0))
            words = (point, expected.status, 49152, *grid, *secondary_probe.snapshot(scan, expected))
            line = f") {scan} {scan + 1}" + "".join(f" {word:08x}" for word in words)
            if scan == 23:
                changes = [c << 16 | s for c, s in enumerate(model.shift) if s]
                line += f" + {len(changes)} {len(changes)}" + "".join(f" {v:08x}" for v in changes)
            yield line


class SecondaryTimingTests(unittest.TestCase):
    def test_selections_and_scan_counts(self):
        lines = list(replies())
        self.assertEqual(len(lines), 8 * 15)
        self.assertLess(max(map(len, (s for s in lines if s.startswith(")")))), 832)
        port = BytesIO(("\n".join(lines) + "\n").encode())
        commands = []

        def read(op):
            commands.append(op)
            return run.read_grid_reply(port).decode().strip()

        messages = []
        held.experiment("secondary-replay", read, messages.append)
        self.assertEqual(commands, [op for i in range(8) for op in [f"\x0a{i}"] + [")"] * 14])
        self.assertEqual(len(messages), 8)
        self.assertEqual(port.read(), b"")

    def test_bad_slot_or_timing_fails(self):
        for scan, field, value, error in (
            (24, -4, "00000000", "tracking or pulse"),
            (24, -2, "00188000", "tracking or pulse"),
            (29, -1, "00000000", "tracking or pulse"),
            (29, 5, "00000000", "incomplete scan timing"),
        ):
            with self.subTest(scan=scan, field=field):
                records = iter(replies())

                def read(op):
                    line = next(records)
                    if line.startswith(f") {scan} "):
                        words = line.split()
                        words[field] = value
                        return " ".join(words)
                    return line

                with self.assertRaisesRegex(ValueError, error):
                    held.experiment("secondary-replay", read, lambda _: None)
