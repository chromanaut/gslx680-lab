"""Experiment 167. Check the live trace independently of the reported points."""

import gzip
import unittest

from lab import held, retry_live
from lab.snapshot_support import Decision
from lab.baseline import starts
from lab.paths import EXAMPLES


class RetryLiveTests(unittest.TestCase):
    def test_idle_resets(self):
        runs = list(starts("retry-idle-a4lite"))
        self.assertEqual([len(fs) for _, fs in runs], [32, 1025] * 2)
        for _, frames in runs:
            self.assertTrue(all(f.retry == 0x100 and not f.point and not f.snapshot[3] for f in frames))

    def test_trace_checks_both_halves_of_home_word(self):
        with gzip.open(EXAMPLES / "retry-idle-a4lite.log.gz", "rt") as log:
            mode, header, raw = [next(log).strip() for _ in range(3)]
        tag = held.MODES[mode]
        self.assertEqual(held.SHORT_COMMANDS[tag], "\x0aR")
        words = raw.split()
        sample = words[-5][4:]
        for high in ("0000", "0103", "0110"):
            words[-5] = high + sample
            with self.assertRaisesRegex(ValueError, "retry decision or attempt count"):
                held.Start(header, tag=tag).frame(" ".join(words))
        # Separate halfword writes copied the trace into the Home sample on hardware.
        words[-5] = "01000100"
        with self.assertRaisesRegex(ValueError, "independent report"):
            held.Start(header, tag=tag).frame(" ".join(words))

    @classmethod
    def setUpClass(cls):
        cls.runs = {name: (frames, trace, changes, scores) for name, frames, trace, changes, scores
                    in retry_live.trials(EXAMPLES / "retry-lifts-a4lite.log.gz")}

    def test_gentle_hold_splits_before_any_fallback(self):
        frames, trace, changed, scores = self.runs["gentle"]
        self.assertEqual(trace, [(Decision.CURRENT, 549, 549)])
        self.assertEqual(changed, [])
        c = scores["Live"]
        self.assertEqual((c["center"], c["center_miss"], c["center_runs"], c["release"]), (398, 21, 6, 6))
        misses = list(retry_live.rejected(frames))
        self.assertEqual(sum(peak < 180 for _, peak, _ in misses), 9)

    def test_missed_tap_crosses_threshold_without_unshifted_support(self):
        frames, trace, changed, scores = self.runs["tap"]
        self.assertEqual((trace, changed), ([], []))
        self.assertEqual(scores["Live"]["pulse"], 0)
        missed = list(retry_live.rejected(frames))
        self.assertEqual([scan for scan, _, _ in missed], list(range(552, 559)))
        self.assertEqual(min(peak for _, peak, _ in missed), 185)
        self.assertEqual(max(rise for _, _, rise in missed), 20)

    def test_one_deferred_admission_and_one_early_release(self):
        frames, trace, changed, scores = self.runs["center"]
        self.assertEqual(trace, [(Decision.REJECT, 563, 563), (Decision.OLDER, 564, 564),
                                 (Decision.CURRENT, 565, 565)])
        self.assertEqual(changed, list(range(565, 575)))
        self.assertEqual(scores["Wait"]["center_runs"], 0)
        self.assertEqual(scores["Live"]["center_runs"], 1)
        self.assertEqual([f.retry for f in frames[563 - 17:566 - 17]], [0x102, 0x113, 0x121])
        self.assertFalse(frames[564 - 17].snapshot[3])
        self.assertEqual([f.snapshot[3] for f in frames[574 - 17:576 - 17]], [1, 0])
        self.assertIn((574, 445, 19), retry_live.rejected(frames))

    def test_pair_coverage_and_release_order(self):
        for label, hits, total in (("bottom", 42, 182), ("center", 0, 180)):
            _, _, _, scores = self.runs[label]
            for c in scores.values():
                self.assertEqual((c["both"], c["pairs"]), (hits, total))
                self.assertEqual((c["switch"], c["extra"], c["home"], c["cancel"]), (0, 0, 0, 0))
