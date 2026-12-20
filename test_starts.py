from contextlib import redirect_stdout
import gzip
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import Mock

import gestures
import run
import starts


EXAMPLES = Path(__file__).with_name("examples")


def load(mode, device="a4"):
    with gzip.open(EXAMPLES / f"starts-{mode}-{device}.log.gz", "rt", encoding="ascii") as log:
        return log.read().splitlines()


class StartupTests(unittest.TestCase):
    def test_idle(self):
        for device in ("a4", "a4lite"):
            rows = load("idle", device)
            self.assertEqual(rows[0], "idle 120")
            self.assertEqual(rows.count("END"), 31)
            self.assertEqual(sum(r.startswith("C ") for r in rows), 3905)
            self.assertIn("30 starts", starts.verify(rows))

    def test_reject_bad_start(self):
        lines = load("idle")
        final = next(i for i, line in enumerate(lines) if line.startswith("H ")) - 2
        for row, column, value in (
            (1, 1, "0"),             # invalid reset time
            (2, 12, "00450000"),     # correction at idle
            (2, 2, "1"),             # spurious IRQ
            (final, 12, "00000000"),  # search never closed
            (final + 2, 2, "47534c48"),
            (final + 3, 3, "65"),      # restart
            (final + 3, 3, lines[final + 2].split()[3]),  # stalled
        ):
            changed = lines.copy()
            fields = changed[row].split()
            self.assertNotEqual(fields[column], value)
            fields[column] = value
            changed[row] = " ".join(fields)
            with self.subTest(row=row, column=column), self.assertRaises(ValueError):
                starts.verify(changed)

    def test_require_complete_watch(self):
        rows = load("idle", "a4lite")
        for bad in (rows[:-1], rows[:-2] + ["DONE"], rows + ["DONE"], rows[:1] + rows[99:]):
            with self.assertRaises(ValueError):
                starts.verify(bad)

    def test_held_starts(self):
        for mode, device, scan, overlap in (
            ("home", "a4", 286, 151), ("home", "a4lite", 269, 152),
            ("center", "a4", 281, 284), ("center", "a4lite", 273, 265),
        ):
            rows = load(mode, device)
            result = starts.verify(rows)
            self.assertIn(f"correction at scan {scan},", result)
            self.assertIn(f"overlap {overlap} scans", result)
            rows[-3] = load("center" if mode == "home" else "home", device)[-3]
            with self.assertRaisesRegex(ValueError, "region"):
                starts.verify(rows)

    def test_incomplete_center_gesture(self):
        # The short first run contains a recovery and a single finger.
        rows = load("center-first")
        frames = gestures.decode_frames(rows[2:-3], 270)
        self.assertEqual(frames[-1].recovery, 273)
        self.assertEqual(sum(bool(f.contacts) for f in frames), 424)
        with self.assertRaisesRegex(ValueError, "sequence"):
            starts.held_result("center", frames, rows[-3])

    def test_idle_recorder(self):
        rows = load("idle")
        port = Mock()
        port.readline.side_effect = [(row + "\n").encode() for row in rows[1:-1]]
        log = StringIO()
        with redirect_stdout(StringIO()):
            run.capture_starts(port, log, "idle", 120)
        self.assertEqual(rows, log.getvalue().splitlines())
        self.assertEqual([call.args[0] for call in port.write.call_args_list],
                         [b"\x13"] * 30 + [b"\x12"] + [b"\x15"] * 60)
