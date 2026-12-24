"""Independent returns and constructed release boundaries for experiment 141."""

import unittest
from collections import Counter

from lab import gentle_center, lift_fades, live_pairs, slow_lifts
from lab.baseline import starts
from lab.paths import EXAMPLES
from lab.rise_probe import grid, proposal, sequence


class ReleaseTests(unittest.TestCase):
    def test_pair_threshold_and_release_pulse(self):
        drop = grid(62, 67, 2, 7)

        def pair(center, bottom):
            return proposal(drop, {62: center + 64, 67: 64, 72: 64, 66: 32,
                                   2: bottom + 64, 7: 64, 12: 64, 6: 32})

        def follow(row):
            rows = sequence(drop, pair(200, 180), row, row)
            return list(slow_lifts.tracked(rows, "Bridge"))[6:11]

        for survivor, row in enumerate((pair(180, 179), pair(179, 180))):
            initial, first, second, release, quiet = follow(row)
            self.assertEqual([i for i, _ in initial.report[0]], [1, 2])
            self.assertEqual(first.report[0], [initial.report[0][survivor]])
            self.assertEqual(first, second)
            self.assertFalse(first.bridged)
            self.assertEqual(release, (([], False, False), True, False))
            self.assertFalse(quiet.pulse)

        # When both fall below 180 together, only the old leader can persist.
        initial, first, release, quiet, _ = follow(pair(179, 178))
        self.assertTrue(first.bridged)
        self.assertEqual(first.report[0], initial.report[0][:1])
        self.assertEqual(release, (([], False, False), True, False))
        self.assertFalse(quiet.pulse)

    def test_fades(self):
        misses = Counter()
        late = []
        count = 0
        for case in lift_fades.cases():
            count += 1
            for rule, (offset, bridges) in lift_fades.evaluate(case).items():
                if offset is None:
                    misses[rule] += 1
                elif offset > 0:
                    late.append((*case[:4], rule, offset, bridges))
        self.assertEqual(count, 80)
        self.assertEqual(misses, {"Current": 12, "Wait": 4, "Bridge": 4})
        self.assertEqual(late, [("gentle-control-a4lite", 3, 1, 8, "Bridge", 1, (1,))])


class LiteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = []
        for name, mode in (("singles", "secondary-lifts"), ("pairs", "secondary-lift-pairs")):
            path = EXAMPLES / f"slow-{name}-a4lite.log.gz"
            cls.runs.extend(slow_lifts.trials(path, mode))

    def test_idle_and_placement(self):
        idle = list(starts("slow-idle-a4lite"))
        self.assertEqual([len(fs) for _, fs in idle], [32, 1025] * 2)
        for _, frames in idle:
            for column in slow_lifts.compare(frames).values():
                self.assertFalse(any(out.pulse for out in column))
        self.assertEqual(len(self.runs), 6)
        for _, _, start, frames, columns in self.runs:
            self.assertTrue(start.rule.paused)
            self.assertEqual(len(frames), 1025)
            for column in columns.values():
                self.assertFalse(any(o.report[1] or o.report[2] for o in column))
                self.assertEqual(column[:live_pairs.RETURN], columns["Current"][:live_pairs.RETURN])
                self.assertFalse(column[live_pairs.RETURN - 1].pulse)
                self.assertFalse(column[-1].pulse)

    def test_frozen_rules(self):
        # Reference center scans, missed scans, runs, pulse mismatches, last offset.
        expected = [(419, 34, 1, 35, -37), (472, 11, 1, 11, -10), (0, 0, 0, 0, None),
                    (458, 2, 2, 2, 0), (340, 340, 0, 150, None), (342, 342, 0, 343, None)]
        for i, (run, result) in enumerate(zip(self.runs, expected, strict=True)):
            _, _, start, frames, columns = run
            self.assertEqual(columns["Wait"], columns["Bridge"])
            if i < 5:
                self.assertEqual(columns["Current"], columns["Wait"])
            for rule, outputs in columns.items():
                counts = slow_lifts.score(start, frames, outputs)
                self.assertFalse(counts["extra"] or counts["switch"] or counts["bridge"])
                actual = (counts["center"], counts["center_miss"], counts["center_runs"],
                          counts["pulse_diff"], counts.get("center_end"))
                if i == 5 and rule != "Current":
                    self.assertEqual(actual, (342, 17, 1, 17, -14))
                    self.assertEqual(counts["center_start"], 3)
                else:
                    self.assertEqual(actual, result)
                if i == 2:
                    self.assertFalse(counts)

    def test_lift_orders(self):
        # The second pair was already missing its center finger before the join.
        _, _, start, frames, _ = self.runs[4]
        decisions = {d.scan: d for d in gentle_center.trace(start, frames)}
        self.assertEqual([decisions[i].corrected for i in (599, 600)], [65, 204])
        self.assertEqual(decisions[600].rises, (115, 41, 36, 27, 9))
        self.assertTrue(all(decisions[i].gate == "cluster" for i in range(600, 750)))
        self.assertEqual(decisions[750].gate, "ordinary")

        for run, expected in zip(self.runs[3:5], [(169, 169, 169, 2), (190, 0, 282, 1)], strict=True):
            _, _, start, frames, columns = run
            outputs = columns["Current"]
            counts = slow_lifts.score(start, frames, outputs)
            pairs, both, bottom, label = expected
            self.assertEqual((counts["pairs"], counts["both"], counts["bottom"]), (pairs, both, bottom))
            self.assertEqual((counts["bottom_miss"], counts["bottom_runs"]), (0, 1))
            ids = [i for out in outputs[live_pairs.RETURN:] for i, point in out.report[0]
                   if slow_lifts.region(point) == "bottom"]
            self.assertEqual(ids, [label] * bottom)
