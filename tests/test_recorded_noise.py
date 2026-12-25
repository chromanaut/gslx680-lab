"""Experiment 146. Recorded controls under interrupted startup offsets."""

from collections import Counter
import unittest

from lab import pair_shape, recorded_noise as noise
from lab.slow_lifts import Output


class RecordedNoiseTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Cover both bank phases, a startup without shifts, an idle segment,
        # a missed retap, a recovered retap and both kinds of transition.
        selected = {
            ("a4", 2, "return/3"),
            ("a4", 6, "return/3"),
            ("a4", 6, "common-touch/0"),
            ("a4", 6, "common-touch/1"),
            ("a4lite", 2, "local-idle/0"),
            ("a4lite", 2, "return/5"),
            ("a4lite", 7, "local-touch/1"),
        }
        cases = [c for c in noise.cases() if (c.device, c.donor, c.source) in selected]
        cls.results, cls.signals = noise.totals(cases)

    def test_contacts_and_releases(self):
        for device, trials in (("a4", 4), ("a4lite", 3)):
            for bottom in (True, False):
                for rule in pair_shape.RULES:
                    counts = self.results[device, bottom, rule]
                    self.assertEqual(counts["trials"], trials)
                    self.assertEqual(counts["holds"], counts["lifts"])
                    self.assertEqual(counts["pairs"], counts["detected"] if bottom else 0)
                    for key in ("false", "switches", "late"):
                        self.assertEqual(counts[key], 0)
                self.assertEqual(self.results[device, bottom, "Wide"],
                                 self.results[device, bottom, "Falloff"])
        self.assertEqual(self.results["a4lite", True, "Wide"]["seen"], 3)
        self.assertEqual(self.signals["a4", "missed"],
                         Counter({"holds": 2, "highest": 148, "without shifts": 1}))

    def test_transition_shapes(self):
        for device, phase, when, count in (
                ("a4", "lift", "after", 2),
                ("a4lite", "lift", "after", 1),
                ("a4lite", "other", "before", 1)):
            stats = self.signals[device, phase]
            self.assertEqual(stats[when], count)
            self.assertEqual(stats["wide"], count)
            self.assertEqual(stats["falloff"], count)
            self.assertEqual(stats["repeat"], 0)
            self.assertEqual(stats["threshold"], 0)
        idle = self.signals["a4lite", "idle"]
        self.assertEqual(idle["shifted"], 196)
        self.assertEqual(idle["wide"], 0)

    def test_score_flags_extra_finger_late_lift_and_id_change(self):
        case = noise.Case("a4", 6, "test", True, [], [True, False, False, False])
        pair = [(1, (300, 400)), (2, (300, 800))]
        swapped = [(2, (300, 400)), (1, (300, 800))]
        outputs = [Output((points, False, False), pulse, False)
                   for points, pulse in ((pair, True), (swapped, True), ([], True), ([], False))]
        scores = noise.score(case, [None] * noise.PREFIX + outputs)
        for key in ("false", "late", "switches"):
            self.assertEqual(scores[key], 1)
        outputs[2] = outputs[-1]
        with self.assertRaisesRegex(ValueError, "release pulse"):
            noise.score(case, [None] * noise.PREFIX + outputs)
