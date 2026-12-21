import unittest

from lab.coordinates import GRID, THRESHOLD
from lab.nearby import replay, trials
from lab.recovery import CLOSED


class NearbyTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rounds = {t.number: t for t in trials()}

    def test_only_last_held_scan_changes(self):
        self.assertEqual(list(self.rounds), [2, 3, 6])
        for trial, scan in zip(self.rounds.values(), (381, 390, 383), strict=True):
            index = scan - 17
            self.assertEqual(index, trial.lift - 1)
            rows = trial.pulse(57)
            self.assertEqual(rows[:index], trial.rows[:index])
            self.assertEqual(rows[index + 1:], trial.rows[index + 1:])
            self.assertLess(trial.rows[index][57], THRESHOLD)
            self.assertEqual(rows[index][57], THRESHOLD)
            self.assertEqual(rows[index][:57] + rows[index][58:],
                             trial.rows[index][:57] + trial.rows[index][58:])

    def test_threshold_and_home(self):
        for n, expected in ((2, (1, 1, 1, 1, 0)), (3, (1,) * 5), (6, (0,) * 3)):
            trial = self.rounds[n]
            base = replay(trial, trial.rows)
            self.assertTrue(all(v == 1 for v in base.retap))
            for c in (trial.center, 140):
                self.assertEqual(replay(trial, trial.pulse(c, THRESHOLD - 1)), base)
            self.assertEqual(replay(trial, trial.pulse(0)), base)
            home = replay(trial, trial.pulse(140))
            self.assertEqual((home.decision, home.retap, home.outside, home.home), (CLOSED, expected, 0, 0))
            self.assertFalse(any(home.shifts))

    def test_central_square_and_its_border(self):
        trial = self.rounds[6]
        # Use physical rows and columns independently of the rule's neighbor lookup.
        for row in range(6, 10):
            for col in range(3, 7):
                c = GRID[10 * row + col]
                result = replay(trial, trial.pulse(c))
                inside = row in (7, 8) and col in (4, 5)
                self.assertEqual(result.retap, (0 if inside else 1,) * 3, c)
                corner = row in (6, 9) and col in (3, 6)
                count = 0 if inside else (3 if corner else 2)
                self.assertEqual(sum(bool(v) for v in result.shifts), count, c)
                self.assertEqual((result.outside, result.home), (0, 0))

    def test_late_correction_and_shortened_tap(self):
        trial = self.rounds[3]
        self.assertEqual(replay(trial, trial.rows).decision, 395)
        delayed = replay(trial, trial.pulse(57))
        self.assertEqual((delayed.decision, delayed.retap), (409, (1,) * 5))
        trial = self.rounds[2]
        self.assertEqual(replay(trial, trial.pulse(72)).retap, (1, 1, 1, 1, 0))

    def test_remote_contact_cannot_replace_retap(self):
        trial = self.rounds[6]
        rows = list(trial.pulse(62))
        row = list(rows[trial.begin])
        row[0] = row[140] = THRESHOLD
        rows[trial.begin] = tuple(row)
        result = replay(trial, rows)
        self.assertEqual((result.retap, result.outside, result.home), ((0, 0, 0), 1, 1))
