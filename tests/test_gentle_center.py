"""Experiment 137. Separate weak first contact from two-finger continuation."""

import unittest

from lab import gentle_center, held, live_pairs
from lab.baseline import starts
from lab.local_noise import samples
from lab.peaks import local_peaks


class GentleCenterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(gentle_center.earlier())

    def test_old_gesture_has_one_contact(self):
        records = samples("local-touch")[:236]
        self.assertEqual([len(local_peaks(r[-1])) for r in records], [0] * 93 + [1] * 119 + [0] * 24)
        self.assertEqual([max(r[-1][:140]) for r in records[92:95]], [42, 212, 326])
        self.assertEqual([r[1] for r in records[92:95]], [383, 386, 389])

    def test_first_crossing(self):
        self.assertEqual([(n, p) for n, p, _ in self.cases],
                         [(n, p) for n in range(1, 5) for p in (0, 1)])
        self.assertEqual([trials[0][93][1] for _, _, trials in self.cases],
                         [168, 173, 91, 94, 118, 122, 132, 135])
        for n, _, (original, delayed, _) in self.cases:
            self.assertEqual(original[93][0], "below")
            if n == 2:
                self.assertEqual([r[0] for r in original[94:96]], ["below", "ordinary"])
            else:
                self.assertEqual((original[94][0], delayed[94][0]), ("cluster", "accepted"))
        original, delayed, _ = self.cases[4][2]
        self.assertEqual(original[94], ("cluster", 236, (93, 56, 29, 21, 29)))
        self.assertEqual(delayed[94], ("accepted", 236, (260, 166, 107, 71, 107)))

    def test_skip_only_reference_writes(self):
        totals = []
        for _, _, trials in self.cases:
            counts = []
            for trial in trials:
                self.assertEqual([r[1] for r in trial], [r[1] for r in trials[0]])
                self.assertTrue(all(r[0] == "below" for r in trial[:93] + trial[212:]))
                counts.append(sum(g in ("ordinary", "accepted") for g, _, _ in trial[93:212]))
            totals.append(counts)
        self.assertEqual(totals, [[0, 2, 2], [0, 77, 77], [4, 4, 117], [3, 3, 91]]
                         + [[0, 118, 118]] * 4)

    def test_full_rate_control(self):
        start, frames = list(starts("secondary-pairs-a4lite"))[3]
        rows = list(gentle_center.trace(start, frames))
        self.assertEqual(len(rows), 641)
        self.assertEqual(gentle_center.first(rows, "reference"), 527)
        self.assertEqual(gentle_center.first(rows, "contacts", 1), 527)
        self.assertEqual(sum(r.contacts for r in rows), 233)
        self.assertTrue(all(r.replaced == (not r.contacts) for r in rows))

    def test_prompts(self):
        self.assertEqual(held.MODES["secondary-gentle"], "x")
        self.assertEqual(live_pairs.GENTLE_ROUNDS, ("gently", "normally", "normally", "gently"))
        for cue in live_pairs.GENTLE_ROUNDS:
            self.assertEqual(live_pairs.gentle_actions(cue),
                             {64: "Tap bottom", 224: "Lift all", 384: f"Hold {cue}", 850: "Lift all"})
