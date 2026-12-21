import unittest

from lab.centered_retaps import Sample
from lab.lift_rebound import rebound
from lab.pause_recovery import changes, clean_baselines, held, late_rebound, lifts, project, retaps
from lab.recovery import CLOSED
from lab.retap_continuation import cases
from lab.retap_delay import disturbance
from lab.short_gap import SPLIT


def synthetic(rows, first=17, **options):
    frames = [Sample(i, row) for i, row in enumerate(rows, first)]
    return project(frames, 2, **options)


class PauseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.centered = held("centered-retaps-a4")
        cls.taps = held("follow-touch-a4") + cls.centered
        cls.lifts = held("lift-control-a4") + held("lift-control-repeat-a4")
        cls.recordings = list(cases())

    def test_timing(self):
        def counts(before):
            return [(sum(v > 0 for v in group), sum(group))
                    for group in zip(*retaps(self.taps, before), strict=True)]

        self.assertEqual(len(self.taps), 14)
        restored = [n for _, n in retaps(self.taps)]
        self.assertEqual(restored, [3, 4, 4, 5, 4, 4, 3, 3, 4, 0, 4, 3, 3, 0])
        self.assertEqual(counts(None), [(5, 12), (12, 44)])
        self.assertEqual(counts(7), [(5, 12), (12, 44)])
        self.assertEqual(counts(6), [(5, 12), (10, 36)])
        self.assertEqual(counts(5), [(5, 12), (5, 12)])
        for i in range(1, 5):
            ordinary, pause = counts(i)
            self.assertEqual(ordinary, pause)

    def test_edge_sequences_and_ordinary_touches(self):
        rows = list(lifts(self.lifts))
        self.assertEqual(len(rows), 16)
        self.assertEqual([(n, old, new) for n, old, new in rows if old != new],
                         [(41, CLOSED, 186), (24, CLOSED, 184), (20, CLOSED, 182), (14, CLOSED, 183)])
        minima = list(clean_baselines(self.taps + self.lifts))
        self.assertEqual((len(minima), min(minima)), (30, -120))

    def test_original_recordings_including_screen_and_home(self):
        self.assertEqual(len(self.recordings), 97)
        self.assertEqual(list(changes(self.recordings)), [
            ("six-window 8", CLOSED, 0, [], []),
            ("short-retaps-a4 10", CLOSED, 693, [(818, True)], []),
            ("neighborhood-touch-a4-higher 6", CLOSED, 0, [], []),
            ("centered 6", CLOSED, 134, [], []),
        ])

    def test_late_rebounds(self):
        _, start, frames, _ = next(t for t in self.recordings if t[0] == SPLIT)
        changed, quiet = rebound(frames)
        for trial in (changed, disturbance(start, frames, quiet, -128, 143)):
            self.assertFalse(any(project(trial, start.width).screen[quiet]))
        self.assertEqual(list(late_rebound(*self.centered[5])), [
            ({62: -416}, 25, 179), ({62: -415}, 25, 180),
            ({62: 0}, 25, 595), ({52: 0, 62: 0}, 25, 595),
        ])

    def test_screen_and_home_clear_history_without_extending_deadline(self):
        low = (-300, -300, 0)
        for contact in ((180, 0, 0), (0, 0, 180)):
            rows = [low] * 4 + [contact] + [low] * 4
            self.assertEqual(synthetic(rows).state, 0)
            self.assertEqual(synthetic(rows + [low]).state, 26)
            self.assertEqual(synthetic([contact] * 1019 + [low] * 5).state, 1040)
            self.assertEqual(synthetic([contact] * 1020 + [low] * 5).state, CLOSED)
            self.assertEqual(synthetic([low] * 5 + [contact] + [low] * 8).state, 21)

    def test_temporary_drop_after_ordinary_contact(self):
        # Five clear scans can also produce a spurious correction after
        # an ordinary release. Restoring zero then looks like another press.
        for drop in ((-244, -244, 0), (0, 0, -244)):
            rows = [(300, 0, 0)] + [drop] * 5 + [(0, 0, 0)]
            old = synthetic(rows, pause=False)
            new = synthetic(rows)
            self.assertEqual((old.state, new.state), (CLOSED, 22))
            self.assertFalse(old.screen[-1] or old.home[-1])
            self.assertEqual((new.screen[-1], new.home[-1]), (drop[0] != 0, drop[2] != 0))
