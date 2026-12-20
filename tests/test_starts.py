from contextlib import redirect_stdout
import gzip
from io import StringIO
import unittest
from unittest.mock import Mock, patch

import run
from lab import gestures, starts
from lab.paths import EXAMPLES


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

    def test_short_idle(self):
        for device in ("a4", "a4lite"):
            rows = load("short-idle", device)
            result = starts.verify(rows)
            self.assertIn("30 starts", result)
            self.assertIn("Full window closed at 1041", result)
            self.assertEqual(rows[2].split()[8], "00000011")
            self.assertEqual(sum(r.startswith("C ") for r in rows), 3905)
            self.assertEqual(sum(r.startswith("H ") for r in rows), 60)

    def test_short_and_released_modes_are_distinct(self):
        rows = load("short-idle")
        old = load("idle")
        for a, b in ((rows, old), (old, rows)):
            with self.assertRaisesRegex(ValueError, "invalid slot"):
                starts.verify(a[:1] + b[1:])
        final = next(i for i, line in enumerate(rows) if line.startswith("H ")) - 2
        for row, column, value in ((final, 12, "00000000"), (final + 2, 2, "47534c47"),
                                   (2, 14, "00000000"), (2, 12, "00150000")):
            changed = rows.copy()
            fields = changed[row].split()
            self.assertNotEqual(fields[column], value)
            fields[column] = value
            changed[row] = " ".join(fields)
            with self.subTest(row=row, column=column), self.assertRaises(ValueError):
                starts.verify(changed)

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

    def test_short_held_starts(self):
        for device in ("a4", "a4lite"):
            for mode in ("home", "center"):
                with self.subTest(device=device, mode=mode):
                    rows = load("short-" + mode, device)
                    self.assertIn("correction at scan", starts.verify(rows))
                    port = Mock()
                    port.readline.side_effect = [(row + "\n").encode() for row in rows[1:-1]]
                    log = StringIO()
                    with patch("run.time.sleep"), redirect_stdout(StringIO()):
                        run.capture_starts(port, log, mode, 0, short=True)
                    self.assertEqual(rows, log.getvalue().splitlines())
                    port.write.assert_called_once_with(b"\x01")

    def test_incomplete_center_gesture(self):
        # The short first run contains a recovery and a single finger.
        rows = load("center-first")
        frames = gestures.decode_frames(rows[2:-3], 270)
        self.assertEqual(frames[-1].recovery, 273)
        self.assertEqual(sum(bool(f.contacts) for f in frames), 424)
        with self.assertRaisesRegex(ValueError, "sequence"):
            starts.held_result("center", frames, rows[-3])

    def test_idle_recorder(self):
        for short, mode, start, full in ((False, "idle", 0x13, 0x12), (True, "short-idle", 0x03, 0x02)):
            with self.subTest(mode=mode):
                self.check_idle_recorder(short, mode, start, full)

    def check_idle_recorder(self, short, mode, start, full):
        rows = load(mode)
        port = Mock()
        port.readline.side_effect = [(row + "\n").encode() for row in rows[1:-1]]
        log = StringIO()
        with redirect_stdout(StringIO()):
            run.capture_starts(port, log, "idle", 120, short=short)
        self.assertEqual(rows, log.getvalue().splitlines())
        self.assertEqual([call.args[0] for call in port.write.call_args_list],
                         [bytes([start])] * 30 + [bytes([full])] + [b"\x15"] * 60)
