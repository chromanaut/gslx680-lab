import unittest
from types import SimpleNamespace

from lab import baseline, cadence
from lab.paths import EXAMPLES


class TimingTests(unittest.TestCase):
    def test_rate_uses_consistent_counter_endpoints(self):
        self.assertEqual(cadence.rate(["1 F 5f80 0a 1a", "1.5 F 60c0 8a 99"]), 256)
        for last in ("1 F 60c0 8a 99", "2 F 60c0 08 11", "2 I 60c0 8a 99"):
            with self.assertRaises(ValueError):
                cadence.rate(["1 F 5f80 0a 1a", last])

    def test_only_short_rise_intervals(self):
        edges = [(100, 1), (1100, 0), (14700, 1), (15700, 0), (80000, 1)]
        self.assertEqual(cadence.pulses([SimpleNamespace(edges=edges)]), (1, 14600))

    def test_combined_timing(self):
        for device in ("a4", "a4lite"):
            trials = list(cadence.resets(EXAMPLES / f"starts-idle-{device}.log.gz"))
            self.assertEqual(len(trials), 30)
            for ready, upload, interval in trials:
                self.assertTrue(1_700_000 < ready < 1_900_000)
                self.assertTrue(250_000 < upload < 300_000)
                self.assertTrue(18_000 < interval < 19_000)


class BaselineTests(unittest.TestCase):
    def test_separate_banks_signed_rounding(self):
        rows = [(-8,), (40,), (-5,), (41,), (-7,), (42,)]
        self.assertEqual(list(baseline.replay(rows, 2)), [(-1,), (1,)])
        self.assertEqual(list(baseline.replay(rows, 0)), rows)
        with self.assertRaises(ValueError):
            list(baseline.replay(rows, 3))

    def test_freeze_both_banks_on_contact_or_lift(self):
        for step in (-300, 300):
            rows = [(0,)] * 16 + [(step,), (60,), (0,), (60,)]
            self.assertEqual(list(baseline.replay(rows, 8, refine=True)), rows[16:])

    def test_weak_approach_can_bias_refinement(self):
        # A weak precursor fits inside the quiet gate. The later 200-count
        # sample crosses 180 with a fixed mean but misses with refinement.
        rows = [(0,)] * 16 + [(48,)] * 48 + [(200,)]
        self.assertEqual(list(baseline.replay(rows, 8))[-1], (200,))
        self.assertEqual(list(baseline.replay(rows, 8, refine=True))[-1], (164,))

    def test_virtual_starts_against_original(self):
        cases = list(baseline.retaps())
        self.assertEqual(len(cases), 36)
        paired = [(name, index, frames)
                  for name in ("combined-touch", "lite-combined-touch", "lite-combined-center")
                  for index, frames in enumerate(list(baseline.runs(name))[1:], 1)]
        self.assertEqual(len(paired), 5)
        settings = [(n, False, baseline.bank_mean) for n in (0, 32, 8, 4)]
        settings.extend([(8, True, baseline.bank_mean), (8, False, baseline.paired_mean),
                         (8, False, baseline.second_lowest)])
        for samples, refine, estimate in settings:
            failed = [label for _, label, *case in cases
                      if not baseline.score(*case, samples, refine, estimate=estimate)]
            self.assertEqual(failed, ["six-window trial 8"])
            self.assertEqual(baseline.overlaps(paired, samples, refine, estimate=estimate),
                             [("combined-touch", 2, 566, (False, True), (True, True))])
