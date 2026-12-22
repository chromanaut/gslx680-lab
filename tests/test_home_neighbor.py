import unittest

from lab.centered_retaps import Sample
from lab.guarded_retaps import grid_recordings
from lab.home_neighbor import CASES, CELLS, quiet, release, replay, returns
from lab.home_pause import pulse, trials
from lab.retap_home import Trial
from lab.retap_rise_only import proposals_with_home, tap_counts


class HomeNeighborTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.recordings = {args[:2]: Trial(*args) for args in grid_recordings() if args[:2] in CASES}

    def test_only_an_undecided_home_only_scan_arms_the_check(self):
        channels = (0, 62, 67, 140)
        home = (0, 0, 0, 180)
        low = (0, -300, -300, 0)
        for first, expected in ((home, True), ((180, 0, 0, 180), False),
                                ((0, 0, 0, 179), False), ((180, 0, 0, 0), False)):
            frames = [Sample(i, row) for i, row in enumerate([first] + [low] * 5 + [home, low], 17)]
            paused = [p for _, _, p in proposals_with_home(channels, frames, pause_home=True)]
            self.assertEqual(paused, [False] + [expected] * 7)

    def test_five_scans_must_fit_before_original_deadline(self):
        channels = tuple(range(141))
        clear = (0,) * 141
        home = clear[:140] + (180,)
        low = tuple(-320 if c == 62 else -244 if c in CELLS else 0 for c in channels)
        for gap in (4, 5):
            rows = [clear] * (1023 - gap) + [home] + [low] * (gap + 1) + [clear]
            frames = [Sample(i, row) for i, row in enumerate(rows, 17)]
            self.assertEqual(replay(channels, frames)[-1], (gap == 5, False, False))

    def test_long_home_press_shortens_one_tap(self):
        t = self.recordings[90, 6]
        counts = dict(trials(t, model=replay, score=tap_counts))
        for label in ("Home x1", "Home x3", "Home + center x1", "Home + center x3",
                      "Below threshold", "Home at retap"):
            self.assertEqual(counts[label], (3, 3, 3))
        self.assertEqual(counts["Home until 4 scans before retap"], (0, 0, 0))
        for gap in (5, 6):
            begin, end = t.tap
            first = t.lift - 1
            frames = pulse(t, first, begin - first - gap)
            self.assertEqual(replay(t.start.channels, frames)[begin:end],
                             [(True, True, True), (True, False, True), (True, False, True)])

    def test_independent_quiet_scans_and_release(self):
        for key, size, accepted in zip(CASES, (648, 658, 641), ([632], [590, 596], []), strict=True):
            t = self.recordings[key]
            rows = list(quiet(t))
            self.assertEqual(len(rows), size)
            self.assertTrue(all(row[0] for _, row in rows))
            self.assertEqual([scan for scan, row in rows if row[1]], [590] if key == (94, 3) else [])
            self.assertEqual([scan for scan, row in rows if row[2]], accepted)
            for length in (1, 3):
                self.assertEqual(release(t, length), (length, 0, length if accepted else 0))

    def test_three_and_four_cell_returns(self):
        for key, scans in zip(CASES, (3, 5, 5), strict=True):
            for center in (False, True):
                rows = dict(returns(self.recordings[key], center))
                self.assertEqual(len(rows), 5)
                for cells, (scan, early, counts) in rows.items():
                    # Two triples still start early at 590. One at 592 keeps
                    # the whole next tap even when the early report is rejected.
                    at_590 = scan == 590 and 52 in cells and 57 in cells
                    at_592 = scan == 592 and cells == (52, 57, 67)
                    active = cells == CELLS or at_590 or at_592
                    self.assertEqual(early, (at_590 or (active and not center), at_590, at_590))
                    self.assertEqual(counts, (scans if active else 0,) * 3)
