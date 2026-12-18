from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from run import capture_wake, reconnect
import wake


EXAMPLES = Path(__file__).with_name("examples")


class WakeTests(unittest.TestCase):
    def test_reconnect(self):
        port = Mock()
        with (patch.dict("sys.modules", serial=Mock(SerialException=OSError)),
              patch("run.locate", side_effect=[SystemExit("absent"), "new", "new"]) as locate,
              patch("run.time.sleep")):
            port.open.side_effect = [OSError("busy"), None]
            reconnect(port, "a4lite", "config")
        self.assertEqual(port.port, "new")
        self.assertEqual(port.open.call_count, 2)
        self.assertEqual([c.args for c in locate.call_args_list], [("a4lite", "config")] * 3)

    def test_capture(self):
        port = Mock()
        reply = "$ G 1 00000064 500000 < 0000007f 014001c0 1500000 2168 1"
        with (patch("run.time.sleep"), patch("run.reconnect") as resume, patch("run.check", side_effect=[86, 140]),
              patch("run.command", side_effect=["ARMED", "A4", reply]) as cmd, patch("sys.stdout", new=StringIO())):
            log = StringIO()
            capture_wake(port, log, "touch", "a4lite", "config")
        self.assertEqual([c.args[1] for c in cmd.call_args_list], ["%", "?", "$"])
        port.close.assert_called_once()
        resume.assert_called_once_with(port, "a4lite", "config")
        self.assertEqual(log.getvalue().splitlines(), ["touch", reply])

    def test_missed_first_contact(self):
        # A later pulse in the same four-scan burst still has the right point.
        line = "$ G 1 00000066 498000 < 00000081 014001c0 2500000 2168 1"
        self.assertFalse(wake.parse(line, "contact").first_pulse("contact"))
        for cause in ("R", "T", "?"):
            trial = wake.parse(line.replace(" G ", f" {cause} ").replace("0081", "0080"), "contact")
            self.assertFalse(trial.first_pulse("contact"))
        for invalid in (line.replace(" G ", " X "), line.replace("0066", "0067"),
                        line.replace("0081", "0060"), line.replace("498000", "2500000")):
            with self.subTest(line=invalid), self.assertRaises(ValueError):
                wake.parse(invalid, "contact")

    def replay(self, mode):
        name, trials = wake.load(EXAMPLES / f"wake-{mode}.log.gz")
        self.assertEqual(name, mode)
        self.assertTrue(all(t.poll.scan > t.before for t in trials))
        return trials

    def test_timer_control(self):
        trials = self.replay("control")
        self.assertTrue(all(t.cause == "T" and not t.level and t.poll.point is None for t in trials))

    def test_scheduled_wakes(self):
        for mode in ("periodic", "contact"):
            trials = self.replay(mode)
            self.assertTrue(all(t.level and t.first_pulse(mode) for t in trials))
            self.assertIn("12/12", wake.summarize(mode, trials))

    def test_live_touch(self):
        trial, = self.replay("touch")
        self.assertEqual((trial.cause, trial.level, trial.elapsed), ("G", 1, 20389033))
        self.assertEqual((trial.before, trial.poll.scan, trial.poll.point), (100, 1200, (343, 420)))
