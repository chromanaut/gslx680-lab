"""Experiment 133. When can a missed first finger become the reference?"""

from collections import Counter
import unittest

from lab import clear_reference as clear
from lab import mixed_traces
from lab.distant_probe import grid
from lab.peaks import NEIGHBORS, local_peaks
from lab.retap_timing import rises
from lab.rise_probe import proposal, sequence


class ClearReferenceTests(unittest.TestCase):
    def test_fixed_masks(self):
        totals = {rule: Counter() for rule in clear.RULES}
        gains = {}
        for name, _, scores in clear.trials():
            for rule, counts in scores.items():
                totals[rule].update(counts)
            if scores["Cluster"]["added"]:
                gains[name] = scores["Cluster"]["added"], scores["Cluster"]["drops"]
        self.assertEqual(gains, {"local-touch/548": (14, 0), "motion-touch/342": (176, 9)})
        self.assertEqual([(s["pairs"], s["drops"], s["immediate"]) for s in totals.values()],
                         [(2189, 10, 11), (2365, 19, 12), (2379, 14, 13),
                          (2379, 14, 13), (2203, 5, 12)])
        for counts in totals.values():
            self.assertEqual((counts["reference"], counts["single"]), (2514, 5755))
            self.assertEqual((counts["switches"], counts["cancels"]), (0, 20))
            self.assertEqual((counts["raw split"], counts["added split"]), (169, 0))

    def test_stationary_tail(self):
        name = "motion-touch/342"
        rows = next(rows for key, rows in mixed_traces.traces() if key == name)
        data = mixed_traces.masked(rows, mixed_traces.footprints(rows)[0])
        ps = clear.replay(data, "Cluster")[mixed_traces.PREFIX:-2]
        self.assertFalse(any(p.report[0] for p in ps[:62]))
        self.assertEqual(len(ps[62].report[0]), 2)
        self.assertEqual(len(ps[-97].report[0]), 2)
        self.assertTrue(all(len(p.report[0]) == 1 for p in ps[-96:]))

        # Both peaks are still present. Count failures of the unshifted
        # neighbor check against the pre-touch reference.
        support = []
        for i in range(62, len(ps)):
            if len(ps[i].report[0]) == 2:
                continue
            raw = data[mixed_traces.PREFIX + i]
            shifts = ps[i - 1].shifts
            corrected = [a + b for a, b in zip(raw, shifts, strict=True)]
            peak, = [c for c in local_peaks(corrected) if shifts[c]]
            delta = rises(range(140), raw[:140], data[mixed_traces.PREFIX - 1][:140])
            support.append(max((delta[c] for c in NEIGHBORS[peak] if not shifts[c]), default=None))
        self.assertEqual((len(support), support.count(None)), (104, 28))
        self.assertEqual(max(v for v in support if v is not None), 23)

    def test_spikes_and_delayed_neighbors(self):
        cases = clear.stress()
        self.assertEqual(len(list(clear.disturbances())), 240)
        self.assertEqual([len(added) for added in cases.values()], [66, 80, 80, 72, 68])
        for accepted in cases.values():
            self.assertFalse(any(after == 1 for _, after, *_ in accepted))
            self.assertTrue(cases["Track"] <= accepted)
        self.assertEqual(cases["Cluster"] - cases["Track"],
                         {(4, 4, 320, n, bump) for n in (2, 3, 5) for bump in (24, 64)})
        self.assertEqual(cases["Brief"] - cases["Track"],
                         {(4, 4, 320, 2, bump) for bump in (24, 64)})

    def test_release_forgets_the_held_reference(self):
        drop = grid(62, 67, 72, 77)
        rebound = proposal(drop, {62: 384, 67: 384, 72: 384, 77: 384})
        corner = proposal(rebound, {0: 300, 57: 64})
        data = sequence(drop, proposal(drop, {0: 300}), rebound, corner)
        for rule in clear.RULES:
            down, lift, again, up, quiet = clear.replay(data, rule)[6:11]
            self.assertEqual(down.report, again.report)
            self.assertEqual(len(again.report[0]), 1)
            self.assertFalse(lift.report[0] or up.report[0])
            self.assertTrue(lift.pulse and up.pulse)
            self.assertFalse(quiet.pulse)
