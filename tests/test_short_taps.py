"""Distinguish deliberate taps, lift tails and extra reports before a constructed tap."""

import unittest

from lab import reference_retry, short_taps as taps
from lab.baseline import starts
from lab.slow_lifts import Output


class ShortTapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        grid = list(starts("grid-onsets-a4"))
        cls.weak, cls.short = grid[1][1], grid[5][1]
        cls.slow = list(starts("slow-singles-a4lite"))[1][1]
        cls.gentle = list(starts("margin-lifts-a4"))[1][1]

    def test_cues_exclude_holds_and_lift_controls(self):
        self.assertEqual(taps.tap_window("grid-onsets", 1), (464, None))
        self.assertIsNone(taps.tap_window("grid-onsets", 7))
        self.assertIsNone(taps.tap_window("grid-lifts", 1))
        self.assertEqual(taps.tap_window("distant-lifts", 2), (464, None))
        self.assertEqual(taps.tap_window("distant-movement", 1), (464, None))
        self.assertEqual(taps.tap_window("secondary-pairs", 2), (384, 570))
        self.assertIsNone(taps.tap_window("secondary-pairs", 3))
        self.assertIsNone(taps.tap_window("slow-singles", 1))

    def test_tap_and_lift_tail_have_different_contexts(self):
        self.assertEqual(list(taps.crossings(self.weak, [632])), [(632, 198, 97, 122, False)])
        self.assertEqual(list(taps.crossings(self.slow, [976])), [(976, 194, 36, 101, True)])
        spans = [(self.slow[i].scan, self.slow[j - 1].scan) for i, j in taps.intervals(self.slow)]
        self.assertEqual(spans, [(555, 972), (976, 976)])
        for frames in (self.weak, self.slow):
            out = reference_retry.replay([f.samples for f in frames], 4, "Confirm")
            i, j = list(taps.intervals(frames))[-1]
            self.assertFalse(any(o.report[0] for o in out[i:j]))

    def test_three_scan_retap_and_release_survive(self):
        rows = [f.samples for f in self.short]
        for skip in taps.SKIPS:
            retry = reference_retry.replay(rows, skip, "Retry")
            out = reference_retry.replay(rows, skip, "Confirm")
            self.assertEqual(retry, out)
            self.assertEqual(reference_retry.spans(self.short, out), [(602, 604)])
            self.assertEqual([o.pulse for o in out[604 - 17:607 - 17]], [True, True, False])

    def test_timing_excludes_unrelated_runs(self):
        def score(bits):
            out = [Output(([1] if bit == "1" else [], False, False), True, False) for bit in bits]
            return taps.score(out, 3, 6)

        self.assertEqual(score("01000000"), (0, 1, 1, 0, None, None))
        self.assertEqual(score("01001100"), (2, 2, 1, 0, 1, 0))
        self.assertEqual(score("00111110"), (3, 1, 1, 1, -1, 1))
        self.assertEqual(score("00011001"), (2, 2, 0, 1, 0, -1))

    def test_short_bursts_at_expiry(self):
        def measure(length, delay, rule):
            return taps.burst_score(self.gentle, length, delay, 6, rule)

        self.assertEqual(measure(1, -2, "Retry"), (1, 2, 1, 0, 0, 0))
        self.assertEqual(measure(1, -2, "Confirm"), (0, 0, 0, 0, None, None))
        self.assertEqual(measure(2, 2, "Confirm"), (1, 1, 0, 0, 1, 0))
        self.assertEqual(measure(2, 3, "Retry"), (0, 1, 1, 0, None, None))
        self.assertEqual(measure(3, 3, "Confirm"), (0, 0, 0, 0, None, None))
