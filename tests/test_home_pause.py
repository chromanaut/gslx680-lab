import unittest

from lab.distant_recovery import Distant
from lab.guarded_retaps import ScreenPause, grid_recordings
from lab.home_pause import history, rebound, trials
from lab.recovery import CLOSED
from lab.retap_home import Trial


class HomePauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        selected = {(90, 6), (94, 3), (96, 2), (96, 6)}
        cls.recordings = {args[:2]: Trial(*args) for args in grid_recordings() if args[:2] in selected}

    def test_five_fresh_scans_and_fixed_deadline(self):
        for model in (Distant, ScreenPause):
            for gap in (4, 5):
                rule = model((62, 67, 140), 16, pause_home=True)
                last = 1040
                low = (-300, -300, -300)
                for scan in range(last - gap - 4, last - gap):
                    rule.step(scan, low)
                rule.step(last - gap, (-300, -300, 180))
                self.assertFalse(rule.history)
                for scan in range(last - gap + 1, last + 2):
                    rule.step(scan, low)
                self.assertEqual(rule.state, last if gap == 5 else CLOSED)
                self.assertEqual(rule.shift, [236, 236, 0] if gap == 5 else [0, 0, 0])

    def test_simultaneous_contact_keeps_screen_exclusions(self):
        for model, near in ((Distant, 0), (ScreenPause, 236)):
            rule = model((66, 52, 62, 2, 7, 140), 16, pause_home=True)
            rule.step(17, (180, 0, 0, 0, 0, 180))
            for scan in range(18, 24):
                rule.step(scan, (-300,) * 6)
            self.assertEqual(rule.state, 22)
            self.assertEqual(rule.shift, [near, near, near, 236, 236, 0])

    def test_home_cannot_reopen_or_extend_a_decision(self):
        rule = Distant((62, 67, 140), 16, pause_home=True)
        for scan in range(17, 22):
            rule.step(scan, (-300, -300, 0))
        rule.step(22, (0, 0, 180))
        for scan in range(23, 30):
            rule.step(scan, (0, 0, -300))
        self.assertEqual(rule.state, 21)
        self.assertEqual(rule.shift, [236, 236, 0])

    def test_original_starts_and_recorded_home(self):
        self.assertEqual(history(), (97, 5, 4834, 2128, 1052))

    def test_home_duration_and_timing(self):
        for key, t in self.recordings.items():
            n = 3 if key == (90, 6) else 5
            results = dict(trials(t))
            self.assertEqual(results["Below threshold"], (n, n))
            self.assertEqual(results["Home at retap"], (n, n))
            for length in (1, 3):
                self.assertEqual(results[f"Home x{length}"], (0, n))
                self.assertEqual(results[f"Home + center x{length}"], (0, n))
            self.assertEqual(results["Home until 4 scans before retap"], (0, 0))
            stable = key in ((90, 6), (96, 6))
            self.assertEqual(results["Home until 5 scans before retap"], (0, n if stable else 0))
            self.assertEqual(results["Home until 6 scans before retap"], (0, n))

    def test_early_reports_and_hidden_taps(self):
        for key, scan, n in (((90, 6), 628, 3), ((94, 3), 590, 5), ((96, 6), 592, 5)):
            t = self.recordings[key]
            for center in (False, True):
                self.assertEqual(rebound(t, center, (57, 62, 67)), (scan, (False, False), (0, 0)))
                early = not center or scan == 590
                self.assertEqual(rebound(t, center, (52, 57, 62, 67)), (scan, (False, early), (0, n)))
