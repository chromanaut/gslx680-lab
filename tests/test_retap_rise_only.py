import unittest

from lab.coordinates import THRESHOLD
from lab.guarded_retaps import grid_recordings
from lab.retap_home import Trial
from lab.retap_release import injections, margin, replay as previous
from lab.retap_rise_only import center_returns, nearby_sweep, replay, score
from lab.retap_rises import perturbed_trials


class RetapRiseOnlyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The CLI runs both durations at every location. Focus CI on the misses.
        selected = {(90, 1), (90, 6), (94, 3), (96, 6)}
        cls.trials = {args[:2]: Trial(*args) for args in grid_recordings() if args[:2] in selected}

    def test_missed_center_retaps_against_previous_replay(self):
        for key, scans in (((90, 6), 3), ((94, 3), 5), ((96, 6), 5)):
            t = self.trials[key]
            frames = t.raised(t.center, t.lift - 1, 1, THRESHOLD)
            rows = replay(t.start.channels, frames)
            self.assertEqual([a for a, b in rows], [row[2] for row in previous(t.start.channels, frames)])
            self.assertEqual(score(t.start.channels, frames, t.tap), (0, scans))

    def test_nearby_and_home_are_separate(self):
        t = self.trials[90, 6]
        nearby = nearby_sweep(t, 3)
        self.assertEqual({c for c, (a, b) in nearby.items() if not a and b}, {52, 57, 62, 67})
        self.assertEqual([b for a, b in nearby.values()], [3] * 9)
        home = t.raised(140, t.lift - 3, 3, THRESHOLD)
        self.assertEqual(score(t.start.channels, home, t.tap), (0, 0))
        quiet = self.trials[90, 1]
        self.assertEqual(score(quiet.start.channels, quiet.frames, quiet.tap), (0, 0))

    def test_rebounds_at_the_recovered_center(self):
        rows = list(center_returns(self.trials[90, 6]))
        self.assertEqual(len(rows), 28)
        self.assertEqual([r for r in rows if any(r[-1])], [
            (391, False, (52, 57, 62, 67), (False, True)),
            (632, True, (52, 57, 62, 67), (False, True))])

    def test_previous_early_reports_and_delayed_releases(self):
        rows = list(injections(model=replay))
        self.assertEqual(len(rows), 74)
        self.assertEqual([r for r in rows if not r[2]], [(1, 526, False, 3, 1, (1, 1))] * 4)
        for _, _, tail, size, length, counts in rows:
            if tail:
                self.assertEqual(counts, (length, length) if size == 4 else (0, 0))
        self.assertEqual(list(margin(model=replay)), [
            (0, (False, False)), (6, (False, False)), (7, (True, True))])

    def test_false_presses_and_shortened_tap(self):
        self.assertEqual([score(*args) for _, args in perturbed_trials()],
                         [(0, 0), (0, 0), (0, 0), (1, 1), (1, 1)])
