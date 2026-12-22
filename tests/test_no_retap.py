import unittest

from lab.no_retap import prepare, recordings


class NoRetapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.controls = {(t.exp, t.number, home): prepare(t, home)
                        for t in recordings() for home in (False, True)}

    def test_recorded_and_replayed_lifts_stay_clear(self):
        self.assertEqual(len(self.controls), 12)
        total = 0
        for (exp, number, home), c in self.controls.items():
            t = c.trial
            self.assertFalse(any(f.point is not None for f in t.frames[t.lift:]))
            self.assertEqual(c.reports, (0, 0))
            self.assertEqual(c.path, "nearby" if number == 1 else "distant")
            self.assertEqual(c.first, t.lift + 6)
            if home:
                original = self.controls[exp, number, False]
                self.assertEqual(c.shifts, original.shifts)
            else:
                total += len(t.frames) - t.lift
        self.assertEqual(total, 3924)

    def test_distant_four_cell_return_requires_a_neighbor_only_after_home(self):
        for home in (False, True):
            c = self.controls[94, 5, home]
            self.assertEqual(c.shifts, {62: 379, 67: 381, 72: 351, 77: 355})
            rows = list(c.windows(tuple(c.shifts)))
            self.assertEqual([sum(w.length == n for w in rows) for n in (1, 2, 3)], [655, 654, 653])
            for w in rows:
                self.assertEqual(w.reports, (0, 0) if home else (w.length, w.length))
            for w in (rows[0], rows[2], rows[-3], rows[-1]):
                c.check(w)

    def test_nearby_only_and_smaller_returns(self):
        for key, cells in (((90, 1), (52, 57, 62, 67)), ((94, 1), (63, 67, 73, 77)),
                           ((90, 5), (77,)), ((94, 5), (62, 67, 72))):
            c = self.controls[key + (False,)]
            windows = list(c.windows(cells))
            self.assertTrue(windows)
            self.assertFalse(any(any(w.reports) for w in windows))
            c.check(windows[2])

    def test_uncorrected_and_home_channels_are_ineligible(self):
        c = self.controls[94, 5, True]
        for cells in ((), (140,), (62, 0)):
            with self.assertRaises(ValueError):
                list(c.windows(cells))
