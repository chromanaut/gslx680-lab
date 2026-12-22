import unittest

from lab.combined_recovery import measure
from lab.guard_paths import full_grids, replay, restored
from lab.guarded_retaps import grid_recordings
from lab.partial_neighbors import controls
from lab.partial_rise import paired_frames
from lab.post_lift_neighbors import decisions
from lab.retap_home import Trial


class GuardPathTests(unittest.TestCase):
    def test_full_grid_reports_and_coordinates(self):
        changes = {}
        for exp, n, start, frames in full_grids():
            changes[exp, n] = list(restored(start, frames))
        self.assertEqual(len(changes), 34)
        lost = {}
        moved = []
        for key, rows in changes.items():
            for scan, target, guard, far, near in rows:
                self.assertIsNotNone(target)
                self.assertIsNotNone(guard)
                self.assertIsNotNone(near)
                if far is None:
                    lost.setdefault(key, []).append(scan)
                if near != guard:
                    moved.append((key, scan, target, guard, near))
        self.assertEqual(lost, {(94, 6): [611], (96, 2): [618, 619, 620, 621, 622],
                                (96, 3): [621], (96, 4): [621, 622, 626]})
        self.assertEqual(moved, [((94, 6), 600, (311, 420), (288, 413), (315, 416))])
        self.assertEqual(sum(map(len, changes.values())), 32)
        self.assertEqual([len(changes[121, n]) for n in range(1, 9)], [0, 6, 2, 0, 0, 4, 0, 0])

    def test_guard_priority_and_paired_disturbances(self):
        trial = next(Trial(*args) for args in grid_recordings() if args[:2] == (94, 3))
        for home in (False, True):
            frames = paired_frames(trial, (52, 57, 62, 67), 2, home=home)
            columns = replay(trial.start, frames)
            self.assertEqual(columns[1], tuple(d.guard for d in decisions(trial.start, frames)))
            self.assertEqual(columns[1], columns[2])
            self.assertEqual(columns[1], columns[3])
            guard = measure(columns, *trial.tap, trial.lift)[1]
            self.assertEqual((guard.scans, guard.early, guard.late), (5, 1, 1))

    def test_broadened_disturbances_stay_quiet(self):
        windows = list(controls((80,), model=replay))
        self.assertEqual(len(windows), 12)
        self.assertTrue(all(counts == (0, 0, 0, 0) for *_, counts in windows))
