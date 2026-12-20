from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab import boot
from lab.paths import EXAMPLES
from run import capture_boot


def record(n):
    return f"* {n} 70 314 413 434 1628 1649 1667 {2*n+1} 00000000 {2*n+2} 00000000"


class BootTests(unittest.TestCase):
    def test_boundaries(self):
        line = record(32)
        trial = boot.parse(line, 32)
        self.assertTrue(trial.clean)
        self.assertEqual(trial.durations, (70, 244, 99, 21, 1194, 21, 1649))
        for row in (line.replace("65 ", "64 "), line.replace("66 ", "67 "),
                    line.replace("65 00000000", "65 014001c0"), line[:-8] + "ffffffff"):
            self.assertFalse(boot.parse(row, 32).clean)
        for row in (line.replace("32 ", "16 "), line.replace("314 ", "413 "), line[:-1],
                    line.replace("434 ", "412 "), line[:-8] + "00000001"):
            with self.subTest(row=row), self.assertRaises(ValueError):
                boot.parse(row, 32)

    def test_capture(self):
        lines = [record(n) for n in boot.ORDER]
        lines[0] = lines[0][:-8] + "ffffffff"
        log = StringIO()
        with (patch("run.command", side_effect=lines) as cmd, redirect_stdout(StringIO()) as out):
            capture_boot(None, log)
        self.assertEqual([c.args[1] for c in cmd.call_args_list], ["*"] * 120)
        self.assertEqual(log.getvalue().splitlines(), lines)
        self.assertIn("29/30", out.getvalue())
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "boot.log"
            for rows in (lines[:-1], lines + [lines[0]], lines[::-1]):
                path.write_text("\n".join(rows))
                with self.assertRaises(ValueError):
                    boot.load(path)

    def test_interrupted(self):
        log = StringIO()
        with (patch("run.command", side_effect=[record(32), RuntimeError("timeout")]),
              redirect_stdout(StringIO()), self.assertRaisesRegex(RuntimeError, "timeout")):
            capture_boot(None, log)
        self.assertEqual(log.getvalue().splitlines(), [record(32), "error timeout"])

    def test_percentiles(self):
        self.assertEqual(boot.p95(range(30, 0, -1)), 29)

    def test_lite_recordings(self):
        for name in ("boot-first", "boot"):
            trials = boot.load(EXAMPLES / f"{name}.log.gz")
            self.assertEqual(len(trials), 120)
            self.assertTrue(all(t.clean for t in trials))
            self.assertEqual([t.samples for t in trials], [32, 16, 8, 4] * 30)
            self.assertTrue(all(sum(t.durations[:-1]) == t.times[-2] for t in trials))
            totals = [boot.p95(t.durations[-1] for t in trials if t.samples == n) for n in boot.SAMPLES]
            self.assertTrue(all(a > b for a, b in zip(totals, totals[1:])))
