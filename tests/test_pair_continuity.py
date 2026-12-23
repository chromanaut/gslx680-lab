"""Experiment 134. Preserve an existing pair without relaxing the first join."""

import unittest

from lab import mixed_traces, pair_continuity as pairs


class ContinuityTests(unittest.TestCase):
    def test_masked_traces(self):
        totals = pairs.totals()
        self.assertEqual((totals["Cluster"]["pairs"], totals["Cluster"]["drops"]), (2379, 14))
        for rule, s in totals.items():
            self.assertEqual((s["reference"], s["switches"], s["cancels"]), (2514, 0, 20))
            self.assertEqual((s["immediate"], s["delayed"], s["never"]), (13, 1, 0))
            self.assertEqual((s["single"], s["raw split"], s["added split"]), (5755, 169, 0))
            if rule != "Cluster":
                self.assertEqual((s["pairs"], s["added"], s["drops"]), (2483, 104, 5))

    def test_short_gaps_and_final_tail(self):
        rows, mask = pairs.motion()
        data = mixed_traces.masked(rows, mask)
        before = pairs.replay(data, "Cluster")[mixed_traces.PREFIX:-2]
        after = pairs.replay(data, "Both")[mixed_traces.PREFIX:-2]
        misses = [i for i in range(62, len(rows)) if len(before[i].report[0]) == 1]
        self.assertEqual(misses, [86, 100, 104, 157, 174, 180, 190, 241] + list(range(246, 342)))
        self.assertEqual(before[:63], after[:63])
        self.assertTrue(all(len(p.report[0]) == 2 for p in after[62:]))
        # Without a previous pair, even a matching position cannot start one.
        tail = mixed_traces.masked(rows[246:247], mask)
        self.assertEqual(len(pairs.replay(tail, "Both")[mixed_traces.PREFIX].report[0]), 1)

    def test_distance_and_stability_limits(self):
        rows, mask = pairs.motion()
        data = mixed_traces.masked(rows, mask)
        ps = pairs.replay(data, "Both")
        i = mixed_traces.PREFIX + 86  # first one-sample gap
        raw, prior = data[i], data[i - 1]
        shifts = ps[i - 1].shifts
        anchor = data[mixed_traces.PREFIX - 1][:140]
        previous = dict(ps[i - 1].report[0])
        current = dict(ps[i].report[0])
        label = max(current, key=lambda k: current[k][0])
        x, y = current[3 - label]

        def check():
            return pairs.follow("Both", raw, shifts, anchor, previous, prior, current[label], label)

        previous[3 - label] = (x + 33, y)
        self.assertIsNone(check())
        previous[3 - label] = (x + 32, y)
        self.assertEqual(check(), (x, y))
        prior = list(prior)
        prior[65] = raw[65] - 64
        self.assertEqual(check(), (x, y))
        prior[65] -= 1
        self.assertIsNone(check())

    def test_staggered_lifts(self):
        cases = pairs.stress()
        self.assertEqual(sum(1 for _ in pairs.lifts()), 128)
        self.assertEqual([len(s) for s in cases.values()], [0, 22, 7, 1, 1])
        self.assertEqual(cases["Both"], {("measured", (50, 55, 60, 65, 70, 75))})
        self.assertTrue(all(len(cells) >= 4 for s in cases.values() for _, cells in s))

    def test_lingering_disturbances(self):
        accepted, extended = pairs.delayed()
        self.assertEqual(len(accepted["Cluster"]), 72)
        for rule in pairs.RULES:
            self.assertEqual(accepted[rule], accepted["Cluster"])
            self.assertEqual(extended[rule], accepted[rule] if rule in ("Near", "Stable") else set())
