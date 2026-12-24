"""Live Lite holds from experiment 139 and the offline comparison in 140."""

import unittest

from lab import live_pairs, slow_approach
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.gentle_center import first, trace
from lab.peaks import screen
from lab.rise_probe import grid, proposal, sequence


class LiveHoldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trials = list(slow_approach.live())

    def test_idle_and_control(self):
        idle = list(starts("gentle-idle-a4lite"))
        self.assertEqual([len(fs) for _, fs in idle], [32, 1025] * 2)
        self.assertFalse(any(f.point or f.snapshot[-1] for _, fs in idle for f in fs))
        for pressure in live_pairs.GENTLE_ROUNDS:
            normal = live_pairs.gentle_actions(pressure)
            self.assertEqual(live_pairs.gentle_actions(pressure, bottom=False),
                             normal | {64: "Keep holding"})
        pre = [[f for f in fs[:live_pairs.RETURN] if f.point] for _, _, fs, _ in self.trials]
        self.assertEqual([len(events) for events in pre], [7, 6, 7, 6, 18, 0, 0, 0])
        self.assertTrue(all(f.point[1] >= 768 for events in pre[:4] for f in events))
        self.assertEqual((pre[4][0].scan, pre[4][-1].scan), (20, 62))
        self.assertTrue(all(f.point[1] < 512 for f in pre[4]))

    def test_reference_and_onsets(self):
        runs = []
        for name in ("gentle-center-a4lite", "gentle-control-a4lite"):
            runs.extend(list(starts(name))[1::2])
        self.assertEqual([s.rule.paused for s, _ in runs], [True] * 5 + [False] * 3)
        expected = [(571, 622, 574, 622), (541, None, 541, 541), (565, None, 565, 565),
                    (603, None, 607, None), (547, None, 547, None), (540, 560, 540, 540),
                    (555, 570, 555, 555), (560, 809, 560, 560)]
        for (s, fs), result in zip(runs, expected, strict=True):
            self.assertEqual(len(fs), 1025)
            self.assertFalse(any(f.home or f.snapshot[2] & 256 for f in fs))
            for f in fs[:live_pairs.RETURN]:
                if f.point:
                    self.assertEqual(len(screen(reference_values(s, f))[1]), 2 if f.point[1] >= 768 else 1)
            rows = list(trace(s, fs))
            self.assertEqual((first(rows, "reference"), first(rows, "raw"),
                              first(rows, "corrected"), first(rows, "contacts", 1)), result)

    def test_live_and_replay(self):
        expected = [(412, 127, 39, 335, 9, 409), (437, 437, 1, 437, 1, 437),
                    (433, 433, 1, 433, 1, 433), (406, 0, 0, 398, 1, 398),
                    (408, 0, 0, 405, 1, 405), (440, 440, 1, 440, 1, 440),
                    (425, 425, 1, 425, 1, 425), (405, 405, 1, 405, 1, 405)]
        bridges = []
        for trial, values in zip(self.trials, expected, strict=True):
            name, n, fs, columns = trial
            length, seen, runs, wait, attempts, bridged = values
            self.assertEqual(sum(f.down for f in fs[live_pairs.RETURN:]), length)
            self.assertEqual([slow_approach.summary(fs, c) for c in columns],
                             [(seen, runs, 0), (wait, attempts, 0), (bridged, 1, 0)])
            self.assertEqual(sum(f.snapshot[-1] for f in fs[live_pairs.RETURN:]), seen + runs)
            for column in columns[1:]:
                self.assertEqual(column[:live_pairs.RETURN], columns[0][:live_pairs.RETURN])
            bridges.extend((name, n, f.scan) for f, r in zip(fs, columns[-1], strict=True) if r.bridged)
        self.assertEqual(bridges, [("gentle-center-a4lite", 1, 880)])

    def test_simulated_holds(self):
        changes = {}
        for key, (current, wait, bridge) in slow_approach.simulated_holds():
            self.assertEqual(wait, bridge)
            if current != bridge:
                self.assertEqual((bridge.gaps, bridge.early), (0, 0))
                changes[key] = current.reported, bridge.reported
        self.assertEqual(changes, {(1, 3, 1): (4, 222), (1, 3, 2): (2, 222),
                                   (1, 2, 2): (0, 216), (1, 2, 4): (0, 215)})

    def test_bridge_needs_a_confirmed_peak_and_cannot_chain(self):
        drop = grid(62, 67)

        def signal(level):
            return proposal(drop, {62: level + 64, 67: 64, 72: 64, 66: 32})

        def active(*levels):
            rows = sequence(drop, *map(signal, levels))
            return [r.screen for r in slow_approach.replay(rows, "Bridge")][6:6 + len(levels)]

        self.assertEqual(active(179, 179), [False, False])
        self.assertEqual(active(180, 116, 116), [True, True, False])
        self.assertEqual(active(180, 115), [True, False])
        self.assertEqual(active(180, 179, 180), [True, True, True])
