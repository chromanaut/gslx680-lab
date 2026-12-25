"""Experiment 154. Pin observable decisions independently of QEMU."""

import unittest

from lab.coordinates import GRID
from lab.margin_probe import cases, predictions
from lab.recovery import CLOSED


def shifts(frame):
    return {c: value for c, value in enumerate(frame.shifts) if value}


class MarginProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.frames = {name: list(predictions(rows)) for name, rows in cases()}

    def test_all_screen_neighborhoods_exclude_home_and_clamp_both_axes(self):
        for i, leader in enumerate(GRID):
            y, x = divmod(i, 10)
            expected = {c: 98 for j, c in enumerate(GRID)
                        if abs(j // 10 - y) <= 1 and abs(j % 10 - x) <= 1}
            expected[leader] = 162
            self.assertEqual(shifts(self.frames[f"neighborhood {leader}"][-1]), expected, leader)

    def test_ordinary_margin_and_home(self):
        for name, expected in (("ordinary", {62: 320, 67: 320, 140: 320}),
                               ("ordinary Home", {140: 320}), ("ordinary weak", {}),
                               ("Home only", {}), ("raw after pause", {62: 366, 67: 366})):
            self.assertEqual(shifts(self.frames[name][-1]), expected, name)

    def test_only_a_single_screen_leader_can_admit_weak_neighbors(self):
        for name in ("paused pair", "paused Home and pair", "limits"):
            self.assertEqual(shifts(self.frames[name][-1]), {62: 162, 67: 98}, name)
        for name in ("isolated", "one short sample"):
            self.assertEqual(shifts(self.frames[name][-1]), {}, name)
        self.assertEqual(shifts(self.frames["two strong"][-1]), {62: 162, 77: 1518})
        self.assertEqual(shifts(self.frames["floor"][-1]), {62: 1518, 67: 161})

    def test_restart_requires_five_new_quiet_scans(self):
        frames = self.frames["restart weak"]
        self.assertTrue(all(not any(f.shifts) for f in frames[:-1]))
        self.assertEqual(frames[-1].status >> 16, 27)
        self.assertEqual(shifts(frames[-1]), {62: 162, 67: 98})

    def test_only_strong_additions_on_a_quiet_follow_up(self):
        initial = {62: 162, 67: 98}
        for name in ("strong join", "below veto", "last join"):
            frames = self.frames[name]
            self.assertEqual(shifts(frames[-3]), initial, name)
            self.assertEqual(shifts(frames[-1]), initial | {77: 162}, name)
        for name in ("late veto", "raw veto", "join overflow", "Home join overflow", "last decision"):
            self.assertEqual(shifts(self.frames[name][-1]), initial, name)

    def test_home_counts_toward_overflow_and_expiry_is_inclusive(self):
        for name in ("overflow", "too late"):
            frame = self.frames[name][-1]
            self.assertEqual((frame.status >> 16, shifts(frame)), (CLOSED, {}), name)
        self.assertEqual(self.frames["last decision"][-1].status >> 16, 1040)

    def test_constructed_false_holds_remain_visible(self):
        for neighbor in (144, 220):
            frames = self.frames[f"false hold {neighbor}"]
            self.assertEqual([len(f.report[0]) for f in frames], [0] * 9 + [1] * 12)
            self.assertTrue(all(f.extra and f.pulse for f in frames[9:]))
