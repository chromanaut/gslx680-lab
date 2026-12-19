from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

import drift
import rollover
from run import capture_rollover
from test_drift import block


EXAMPLES = Path(__file__).with_name("examples")


class RolloverTests(unittest.TestCase):
    def test_two_readers(self):
        for name, counts in (("a4", "A4FF 7, A300 8"), ("a4lite", "A4FF 5, A300 7")):
            self.assertIn(counts, rollover.replay(EXAMPLES / f"rollover-{name}.log.gz"))

    def test_fixed_baseline_after_confirmation(self):
        for name in ("a4", "a4lite"):
            run = drift.replay(EXAMPLES / f"checked-{name}.log.gz")
            self.assertTrue(run.separate)
            self.assertGreaterEqual(run.span, 120_000_000)
            self.assertEqual((run.screen, run.bezel), (0, 0))

    def test_capture(self):
        status = "S b4820000 47534c42 0000a3ff 00000000 00000000 01000000"
        samples = ["/ 0000a4ff 0000a400", "/ 0000a300 0000a3ff"]
        log = StringIO()
        with patch("rollover.SAMPLES", 2), patch("run.command", side_effect=[status, *samples]) as cmd:
            capture_rollover(None, log)
        self.assertEqual([c.args[1] for c in cmd.call_args_list], ["'", "/", "/"])
        self.assertEqual(log.getvalue().splitlines(), samples)
        with patch("run.command", return_value=status.replace("47534c42", "47534c31")):
            with self.assertRaisesRegex(RuntimeError, "signature"):
                capture_rollover(None, log)

    def test_reject_bad_or_stuck_samples(self):
        first = "/ 0000a3ff 0000a3ff"
        for second in (first, "broken", "/ 0000a400 0000a4ff", "/ 0000a401 0000a400"):
            with self.subTest(second=second), self.assertRaises(ValueError):
                rollover.summarize([first, second], 2)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            rollover.summarize([first])

    def test_unconfirmed_overnight_heartbeats_still_fail(self):
        for end in (0xa400, 0x22c00):
            line = block(end, separate=True)
            mixed = line.replace(f" {end} ", f" {end + 255} ")
            with self.assertRaisesRegex(ValueError, "heartbeat"):
                drift.decode(mixed, end, separate=True)
