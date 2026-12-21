import unittest
from dataclasses import replace

from lab.four_scan import proposal, replace_tap
from lab.post_lift import before_cue, classify, measure, recorded, simulated
from lab.retap_continuation import cases


class PostLiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        trials = list(cases())
        cls.groups, cls.skipped, cls.waiting = recorded(trials)
        cls.trials = {name: (start, frames) for name, start, frames, _ in trials}

    def test_one_observation_per_start(self):
        names = [name for group in self.groups.values() for name in group]
        self.assertEqual(len(names), 91)
        self.assertEqual(len(set(names)), len(names))
        self.assertEqual(set(self.trials) - set(names), set(self.skipped))
        self.assertEqual(len(self.skipped), 6)
        # Adjacent raw channel numbers 61 and 62 are not physical neighbors.
        self.assertEqual(self.skipped["join-window 2"], "no adjacent pair")
        for group in self.groups.values():
            for name, row in group.items():
                start, frames = self.trials[name]
                i, _ = proposal(start, frames)
                self.assertEqual(row.scan, frames[i].scan + 1)
                self.assertEqual(row.reference, frames[i+1].peak)

    def test_clear_and_last_clear(self):
        for group, expected in (("Clear", (74, 9, 5, 15.5, 12, 35)),
                                ("Before", (13, 4, 38, 31, 21, 32))):
            rows = self.groups[group].values()
            self.assertFalse(any(r.two for r in rows))
            self.assertEqual((len(rows), sum(r.complete for r in rows), max(r.shared for r in rows),
                              max(r.neighbor for r in rows), max(r.second for r in rows),
                              max(r.peak for r in rows)), expected)

    def test_pre_cue_subset(self):
        self.assertEqual(len(self.waiting), 22)
        self.assertTrue(self.waiting.keys() <= self.groups["Clear"].keys())
        self.assertFalse(any(r.complete for r in self.waiting.values()))
        self.assertEqual(max(r.shared for r in self.waiting.values()), 4)
        name = "second-retaps-a4 7"
        _, frames = self.trials[name]
        lift = next(i for i, f in enumerate(frames) if not f.down)
        self.assertTrue(before_cue(name, frames, lift + 23))
        self.assertFalse(before_cue(name, frames, lift + 24))
        self.assertFalse(before_cue("second-retaps-a4 6", frames, lift + 4))

    def test_returns_and_synthetic_reference(self):
        returns = self.groups["Return"]
        self.assertEqual(len(returns), 4)
        self.assertEqual(sum(r.complete for r in returns.values()), 3)
        self.assertEqual({n for n, r in returns.items() if r.two}, {"centered 4", "centered 8"})
        actual = returns["centered 8"]
        self.assertEqual((actual.shared, actual.neighbor, actual.second, actual.peak, actual.reference),
                         (454, 240, 138, 457, 542))
        start, frames = self.trials["centered 8"]
        for extra in (142, 143):
            trial, span = replace_tap(start, frames, -128, extra, 1)
            self.assertEqual(trial[span.start].peak, 59)  # Copied from the previous scan.
            row = simulated(start, frames, extra)
            self.assertEqual((row.shared, row.neighbor, row.second, row.peak, row.reference),
                             (363, extra, extra, 307, 401))
            self.assertEqual(row.two, extra == 143)

    def test_reject_incomplete_window(self):
        start, frames = self.trials["centered 8"]
        i, shifts = proposal(start, frames)
        with self.assertRaises(ValueError):
            classify(frames[:i+2], i)
        with self.assertRaises(ValueError):
            measure(start, frames[i], frames[i+2], shifts)
        invalid = frames.copy()
        invalid[i] = replace(frames[i], bezel=180)
        with self.assertRaises(ValueError):
            classify(invalid, i)
