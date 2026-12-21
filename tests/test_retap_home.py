import unittest

from lab.guarded_retaps import grid_recordings
from lab.retap_home import Trial, overlaps


class RetapHomeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The CLI sweeps all 18 recordings. Keep a representative subset in CI.
        selected = {(90, 1), (90, 6), (94, 3), (96, 2), (96, 6)}
        cls.trials = {args[:2]: Trial(*args) for args in grid_recordings() if args[:2] in selected}

    def test_recorded_overlap(self):
        self.assertEqual(list(overlaps()), [
            ("combined-touch", 1, 1050, 183, 183, []),
            ("combined-touch", 2, 848, 548, 184, [566]),
            ("lite-combined-touch", 1, 1112, 257, 257, []),
            ("lite-combined-touch", 2, 882, 550, 192, []),
            ("lite-combined-center", 1, 942, 590, 236, [])])

    def test_home_threshold_and_timing(self):
        trial = self.trials[96, 2]
        self.assertEqual(trial.pulse(140, 1, level=179), (0, 5))
        self.assertEqual(trial.pulse(140, 1), (0, 0))
        self.assertEqual(trial.pulse(140, 3), (0, 0))
        self.assertEqual(trial.pulse(140, 1, overlap=True), (0, 5))
        self.assertEqual(trial.pulse(trial.center, 3), (0, 5))

    def test_no_retap_and_bounds(self):
        trial = self.trials[90, 1]
        self.assertEqual(trial.pulse(140, 3), (0, 0))
        self.assertEqual(trial.pulse(trial.center, 1), (0, 0))
        with self.assertRaises(ValueError):
            trial.pulse(140, 1, overlap=True)

    def test_nearby_pulse_preserves_original_samples(self):
        trial = self.trials[90, 6]
        original = trial.frames.copy()
        self.assertEqual(trial.nearby(1), {
            62: (0, 0), 52: (0, 0), 57: (0, 0), 67: (0, 0), 76: (0, 3),
            72: (0, 3), 77: (0, 3), 66: (0, 3), 56: (0, 3)})
        self.assertEqual(trial.frames, original)

    def test_independent_support_and_simultaneous_rises(self):
        for key, support in (((90, 6), [43, 31, 16]), ((94, 3), [61, 71, 95, 75, 34]),
                             ((96, 6), [34, 55, 76, 100, 85, None])):
            trial = self.trials[key]
            self.assertEqual(trial.pulse(trial.center, 3), (0, 0))
            self.assertEqual(list(trial.onset()),
                             [None if v is None else (v, i == 0) for i, v in enumerate(support)])
