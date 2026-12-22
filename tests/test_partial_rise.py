import unittest

from lab.guarded_retaps import grid_recordings
from lab.home_neighbor import CASES, CELLS
from lab.partial_rise import GROUPS, paired, windows
from lab.retap_home import Trial
from lab.retap_reference import Reference
from lab.retap_rises import totals


class PartialRiseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trials = {args[:2]: Trial(*args) for args in grid_recordings() if args[:2] in CASES}
        cls.runs = [w for t in cls.trials.values() for w in windows(t)]

    def test_partial_rise_defers_once_and_only_from_clear(self):
        channels = (62, 52, 57, 67, 66, 56, 72, 77, 42, 82)
        extra = dict.fromkeys(channels, 0), {62: 300, 52: 200, 57: 200}, True
        samples = (0,) * len(channels)
        anchor = (-300, -64, -64) + samples[3:]
        rule = Reference(True, anchor, retain_partial=True)
        self.assertFalse(rule.step(samples, False, extra))
        self.assertEqual(rule.anchor, anchor)
        self.assertTrue(rule.pending)
        self.assertFalse(rule.step(samples, False, extra))
        self.assertEqual(rule.anchor, samples)
        self.assertFalse(rule.pending)

        for rule in (Reference(True, anchor),
                     Reference(True, anchor, active=True, retain_partial=True),
                     Reference(True, (-300, -64, -63) + samples[3:], retain_partial=True)):
            self.assertFalse(rule.step(samples, False, extra))
            self.assertEqual(rule.anchor, samples)
            self.assertFalse(rule.pending)

    def test_tap_coverage_by_duration(self):
        expected = {
            3: ([(3, 15), (12, 52)], [(0, 0), (4, 20)], [(0, 0), (0, 0)]),
            4: ([(3, 13), (3, 13)], [(1, 5), (1, 5)], [(0, 0), (0, 0)]),
        }
        for size, results in expected.items():
            for length, result in enumerate(results, 1):
                rows = [w for w in self.runs if len(w.cells) == size and w.length == length]
                self.assertEqual(len(rows), (4 if size == 3 else 1) * (1947 - 6 * (length - 1)))
                self.assertEqual(totals(w.tap for w in rows if w.tap is not None), result)

    def test_all_extra_reports_fall_in_windows_ending_at_590(self):
        active = [w for w in self.runs if any(w.reports)]
        self.assertEqual(len(active), 8)
        for w in active:
            self.assertEqual(w.scan + w.length - 1, 590)
            previous = w.cells == CELLS or w.length == 1
            self.assertEqual(w.reports, (int(previous), 1))

    def test_paired_returns_extend_only_the_early_contact(self):
        t = self.trials[94, 3]
        for cells in GROUPS:
            previous = cells == CELLS
            early, counts, late = paired(t, cells, 2)
            self.assertEqual(early, (int(previous), 1))
            self.assertEqual(counts, (5 if previous else 0, 5))
            self.assertEqual(late, ((596, (previous, True)),))
            self.assertEqual(paired(t, cells, 1)[2], ())
            self.assertEqual(paired(t, cells, 3), ((0, 0), (0, 0), ()))
