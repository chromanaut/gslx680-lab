from dataclasses import replace
from types import SimpleNamespace
import unittest

from lab.baseline import starts
from lab.idle_rises import Counts, EDGE, gained_onsets, summarize, windows
from lab.short_gap import wide_tap


class RiseTests(unittest.TestCase):
    def setUp(self):
        self.start = SimpleNamespace(width=20, channels=tuple(range(60, 80)) + (140,))
        self.zero = SimpleNamespace(scan=17, samples=(0,) * 21, point=None)

    def measure(self, values, background=0):
        samples = tuple(values.get(c, 0) + background for c in self.start.channels)
        after = SimpleNamespace(scan=18, samples=samples, point=None)
        counts = Counts()
        counts.add(self.start, [self.zero, after])
        return counts

    def test_common_rise_and_home(self):
        counts = self.measure({140: 600}, background=40)
        self.assertEqual((counts.raw_max, counts.raw_pairs), (40, 1))
        self.assertEqual((counts.local_max, counts.pair_max, counts.local_pairs), (0, 0, 0))
        self.assertEqual((counts.centers, counts.complete), (20, 0))

    def test_physical_neighbors_and_distinct_support(self):
        # Channels 62 and 63 are separated by 67 on the panel.
        self.assertEqual(self.measure({62: 64, 63: 64}).pair_max, 0)
        self.assertEqual(self.measure({62: 64, 67: 64}).supported, 0)
        self.assertEqual(self.measure({62: 64, 67: 64, 77: 31}).supported, 0)
        counts = self.measure({62: 64, 67: 64, 77: 32}, background=-20)
        self.assertEqual((counts.pair_max, counts.local_pairs, counts.supported), (64, 1, 1))
        self.assertEqual(self.measure({62: 64, 67: 64, 77: 64}).supported, 1)

    def test_skip_reset_boundaries_and_reject_scan_gaps(self):
        counts = Counts()
        counts.add(self.start, [self.zero])
        counts.add(self.start, [self.zero])
        self.assertEqual(counts.transitions, 0)
        with self.assertRaisesRegex(ValueError, "consecutive"):
            counts.add(self.start, [self.zero, SimpleNamespace(scan=19, point=None)])

    def test_idle_bands_and_possible_contact(self):
        idle = summarize(["follow-idle-a4"])
        self.assertEqual((idle.segments, idle.transitions, idle.complete), (22, 1386, 29620))
        self.assertEqual((idle.local_max, idle.supported, idle.reports), (16, 0, 0))
        edge = summarize([EDGE])
        self.assertEqual((edge.reports, edge.local_pairs, edge.supported), (5, 3, 1))

    def test_measured_onset_and_coverage(self):
        start, frames = list(starts("neighborhood-touch-a4"))[4]
        self.assertEqual(list(gained_onsets(start, frames)),
                         [(140, (52, 57), 501, 289.5, 38.5, 5, 8)])
        early, last, after = windows(frames, wide_tap(frames))
        self.assertEqual([f.scan for f in early], [135, 136, 137, 138])
        self.assertEqual([f.scan for f in last], [138, 139])
        self.assertEqual([f.scan for f in after], list(range(144, 168)))

    def test_pre_tap_rise_stays_separate(self):
        start, frames = list(starts("neighborhood-touch-a4"))[2]
        tap = wide_tap(frames)
        earlier, final, _ = windows(frames, tap)
        gap, last = Counts(), Counts()
        gap.add(start, earlier)
        last.add(start, final)
        self.assertEqual((gap.local_pairs, last.supported, last.pair_max), (0, 1, 90))
        frames[tap[0] - 1] = replace(final[-1], peak=180)
        with self.assertRaisesRegex(ValueError, "clear samples"):
            windows(frames, tap)
