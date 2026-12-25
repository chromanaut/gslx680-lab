"""Check interrupted calibration independently of second-contact confirmation."""

import unittest

from lab import pair_shape, recorded_noise, retap_deficit as deficit


def shifted(rule, neighbor, *, cell=62, paused=True):
    model = deficit.Correction(rule)
    if paused:
        model.report(17, (0,) * 140 + (300,))
    for scan, level in enumerate(neighbor, 18):
        sample = [0] * 141
        sample[67] = -280
        sample[cell] = level
        model.report(scan, tuple(sample))
    return {c: v for c, v in enumerate(model.shift) if v}


class RetapDeficitTests(unittest.TestCase):
    def test_only_a_stable_neighbor_can_complete_a_paused_pair(self):
        values = [-116] * 5
        self.assertFalse(shifted("Current", values))
        self.assertFalse(shifted("Full", values))
        self.assertEqual(shifted("Neighbor", values), {62: 52, 67: 216})
        self.assertEqual(shifted("Both", values), {62: 116, 67: 280})
        self.assertFalse(shifted("Both", values, paused=False))
        self.assertFalse(shifted("Both", values, cell=0))
        self.assertFalse(shifted("Both", values[:4] + [-115]))
        self.assertFalse(shifted("Both", values[:4] + [-181]))
        self.assertEqual(shifted("Both", values[:4] + [-180]), {62: 116, 67: 280})

    def test_margin_and_home(self):
        for rule in deficit.RULES:
            self.assertEqual(shifted(rule, [-210] * 5, paused=False), {62: 146, 67: 216})
            self.assertFalse(shifted(rule, [-210] * 5, cell=140))
        self.assertEqual(shifted("Full", [-210] * 5), {62: 210, 67: 280})

    def test_original_retaps(self):
        trials = {(n, rule): data for n, rule, *data in deficit.matched("a4")}
        self.assertEqual(trials[3, "Current"], [359, None, {67}, {}, 0, 3])
        self.assertEqual(trials[3, "Both"], [359, 384, {67}, {62: 123, 67: 304}, 3, 3])
        for rule in deficit.RULES:
            hits = [trials[n, rule][-2] for n in range(1, 9)]
            self.assertEqual(hits, [0, 3, 3 if rule == "Both" else 0, 2, 5, 3, 0, 0])

    def test_lite_last_sample_crosses_the_continuation_limit(self):
        case = next(c for c in recorded_noise.cases()
                    if c.device == "a4lite" and c.bottom and c.donor == 3 and c.source == "return/5")
        i = recorded_noise.PREFIX + max(j for j, down in enumerate(case.expected) if down)
        _, _, current = deficit.replay(case.rows, "Current")
        _, scans, both = deficit.replay(case.rows, "Both")
        self.assertEqual(current[i - 1], both[i - 1])
        self.assertEqual(dict(both[i - 1].report[0])[2], (352, 480))
        self.assertEqual(dict(current[i].report[0])[2], (291, 487))
        self.assertEqual(scans[i][2][0].candidate.point, (289, 492))
        self.assertEqual(both[i].report[0], [current[i].report[0][0]])
        self.assertFalse(case.expected[i + 1 - recorded_noise.PREFIX])

    def test_recovered_and_rejected_joins(self):
        inputs = [case for case in recorded_noise.cases() if case.bottom and (
            (case.device == "a4" and (case.donor, case.source) in {
                (2, "return/4"), (3, "return/3"), (6, "return/1"), (6, "return/3")})
            or (case.device == "a4lite" and case.donor == 2 and case.source == "local-idle/0"))]
        totals, misses = deficit.transfers(inputs)
        self.assertEqual(len(misses), 4)
        self.assertEqual(misses[3, "return/3"]["Both"], deficit.Trace(223, 3, 2, 0, 0))
        self.assertEqual(misses[6, "return/1"]["Both"], deficit.Trace(187, 0, 0, 0, 0))
        self.assertEqual(misses[6, "return/3"]["Full"].hits, 2)
        self.assertEqual(misses[2, "return/4"]["Neighbor"].hits, 2)
        for counts in totals.values():
            for key in ("lost", "late", "false", "switches"):
                self.assertEqual(counts[key], 0)
        case = inputs[0]
        _, _, outputs = deficit.replay(case.rows, "Current")
        self.assertEqual(outputs, dict(pair_shape.compare(case.rows))["Wide"])
