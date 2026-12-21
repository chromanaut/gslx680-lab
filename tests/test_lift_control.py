from dataclasses import replace
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import held, lift_control
from lab.baseline import starts
from lab.paths import EXAMPLES


class LiftControlTests(unittest.TestCase):
    def test_marked_a4(self):
        idle = held.replay(EXAMPLES / "lift-control-idle-a4.log.gz", lambda _: None)
        self.assertIn("11/11 clear bands", idle)
        original = lift_control.trials(EXAMPLES / "lift-control-a4.log.gz")
        repeat = lift_control.trials(EXAMPLES / "lift-control-repeat-a4.log.gz")
        for trial in original + repeat:
            self.assertEqual(trial.held, 80)
            self.assertEqual((trial.returns, trial.after, trial.home, trial.two), (0, 0, 0, 0))
            self.assertTrue(trial.first.complete)
            self.assertFalse(trial.first.two)
            self.assertEqual(trial.screen, trial.bottom)
            self.assertEqual(trial.closed, bool(trial.bottom))
        self.assertEqual([t.bottom for t in original], [0, 0, 0, 0, 41, 24, 20, 14])
        self.assertEqual([t.bottom for t in repeat], [0] * 8)
        self.assertEqual([t.lift for t in repeat], [83, 85, 78, 78, 78, 79, 83, 80])
        self.assertEqual(max(t.first.shared for t in original), 7)
        self.assertEqual(max(t.first.shared for t in repeat), 6)
        self.assertEqual(max(t.first.peak for t in repeat), 29)
        self.assertEqual(max(t.reference_peak for t in repeat), 70)

    def test_fixed_window_keeps_subsequent_touches(self):
        # Reuse a real retap and gentle hold. The recorder must neither stop
        # at a clear streak nor discard an apparent return.
        with gzip.open(EXAMPLES / "follow-touch-a4.log.gz", "rt", encoding="ascii") as log:
            lines = list(log)
        first = next(i for i, line in enumerate(lines) if line.startswith("f "))
        trial = lines[1:first + 1 + 368]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.log"
            path.write_text("follow-lifts\n" + "".join(trial) * 8 + "end\n")
            cues = []
            held.replay(path, cues.append)
            self.assertEqual(cues, [cue for n in range(1, 9) for cue in (f"{n}/8 Hold center", "Lift")])
            results = lift_control.trials(path)
            self.assertEqual(len(results), 8)
            for trial_result in results:
                self.assertEqual(trial_result.held, 80)
                self.assertEqual(trial_result.lift, 37)
                self.assertEqual(trial_result.returns, 68)
                self.assertEqual(trial_result.screen, 68)
                self.assertEqual(trial_result.after, 68)
            path.write_text("follow-lifts\n" + "".join(trial) * 7 + "".join(trial[:-1]) + "end\n")
            with self.assertRaises(ValueError):
                lift_control.trials(path)

    def test_incomplete_trial_and_missing_lift(self):
        start, frames = list(starts("follow-touch-a4"))[1]
        with self.assertRaises(ValueError):
            lift_control.analyze(start, frames[:367])
        # A trial that never cleared is unresolved, even if there were no reports.
        down = [replace(f, peak=500) for f in frames[:368]]
        result = lift_control.analyze(start, down)
        self.assertIsNone(result.lift)
        self.assertIsNone(result.returns)
        self.assertIsNone(result.after)
        self.assertIsNone(result.reference_peak)
