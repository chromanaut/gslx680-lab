"""Experiment 187. Keep internal dropout and follow-up tap boundaries distinct."""

import unittest

from lab import swipe_grid, swipe_holdout as replay
from lab.baseline import starts_from_log
from lab.paths import EXAMPLES
from lab.slow_lifts import Output


def point(x=None):
    return Output(([] if x is None else [(1, (x, 32))], False, False), True, False)


class SwipeHoldoutTests(unittest.TestCase):
    def test_missing_gesture_and_singleton(self):
        self.assertEqual(replay.compare([point()], [point()]), ([], [], [], 0))
        before = [point(32), point(), point(96), point(), point(), point(320), point()]
        after = [point(32), point(64), point(96), point(128), point(), point(320), point()]
        old, new, gaps, later = replay.compare(before, after)
        self.assertEqual((len(old), len(new), gaps, later), (3, 2, [(1, 0), (2, 1)], 0))
        self.assertEqual(new[1], replay.Run(5, 5, (320, 32), (320, 32), 0))

    def test_jump_requires_consecutive_reports(self):
        outputs = [point(32), point(96), point(161), point(), point(320)]
        self.assertEqual([run.jumps for run in replay.runs(outputs)], [1, 0])

    def test_distinct_protocols(self):
        self.assertEqual([len(block) for block in swipe_grid.HOLDOUT], [4, 4, 4])
        self.assertEqual(len(set(sum(swipe_grid.HOLDOUT, ()))), 12)
        with self.assertRaisesRegex(ValueError, "retry-paced"):
            list(replay.windows(EXAMPLES / "swipe-grid-a4.log.gz"))

    def test_training_windows_replayed_from_calibration(self):
        windows = replay.windows(EXAMPLES / "swipe-grid-a4.log.gz", "retry-swipes")
        results = [replay.compare(before, after) for _, before, after, _ in windows]
        self.assertEqual([len(new) for _, new, _, _ in results], [1] * 12)
        self.assertEqual(sum(a for _, _, gaps, _ in results for a, _ in gaps), 23)
        self.assertEqual(sum(later for _, _, _, later in results), 18)

    def test_injected_taps(self):
        cases = list(replay.tap_cases())
        self.assertEqual(len(cases), 12 * 7 * 2)
        for n, gap, location, merged, jump in cases:
            with self.subTest(n=n, gap=gap, location=location):
                self.assertEqual(merged, gap <= {5: 6, 7: 1, 8: 6, 11: 5}.get(n, 0))
                self.assertEqual(jump, merged and location == "corner")

    def test_lite_idle(self):
        starts = list(starts_from_log(EXAMPLES / "swipe-holdout-idle-a4lite.log.gz", expected="retry-idle"))
        frames = [f for _, rows in starts[1::2] for f in rows]
        self.assertEqual(len(frames), 2050)
        self.assertEqual(max(f.screen_peak for f in frames), 41)
        self.assertFalse(any(f.snapshot[-1] for f in frames))

    def test_pilot_preserves_late_gestures_by_block(self):
        path = EXAMPLES / "swipe-holdout-a4lite.log.gz"
        blocks = replay.windows(path, "retry-holdout")
        results = [replay.compare(before, after) for _, before, after, _ in blocks]
        self.assertEqual([(len(old), len(new), later) for old, new, _, later in results],
                         [(4, 4, 0), (4, 4, 1), (6, 6, 0)])
        self.assertEqual(results[-1][2][::2], [(8, 8)] * 3)

    def test_paced_swipes_and_separate_taps(self):
        path = EXAMPLES / "swipe-paced-a4lite.log.gz"
        windows = list(replay.windows(path))
        results = [replay.compare(before, after) for _, before, after, _ in windows]
        self.assertEqual(len(results), 12)
        for i, (old, new, gaps, later) in enumerate(results):
            x, y = old[0].start
            dx, dy = old[0].end[0] - x, old[0].end[1] - y
            self.assertGreater((dy, dx, -dy, -dx)[i % 4], 100)
            self.assertEqual(len(old), 2 if i == 5 or i >= 8 else 1)
            self.assertEqual(len(new), len(old))
            self.assertEqual(later, int(i == 6))
        self.assertEqual(results[5][2], [(2, 1)])  # Possible bounce, no ground truth.
        signals = [gap for (old, _, _, _), (_, _, _, frames) in zip(results, windows, strict=True)
                   for gap in replay.gap_signals(old, frames)]
        self.assertEqual(signals[0], [(709, 116, 101), (710, 94, 78)])
        self.assertEqual([min(p for _, p, _ in gap) for gap in signals[1:]], [15, 29, 10, 17])
        self.assertEqual([gaps for _, _, gaps, _ in results[8:]], [[(10, 10)]] + [[(7, 7)]] * 3)

    def test_rightward_repeats(self):
        path = EXAMPLES / "swipe-right-a4lite.log.gz"
        results = [replay.compare(before, after) for _, before, after, _ in replay.windows(path, "retry-right")]
        self.assertEqual([later for _, _, _, later in results], [0, 0, 1, 0])
        for old, new, gaps, _ in results:
            self.assertEqual((len(old), len(new), gaps), (1, 1, []))
            self.assertGreater(old[0].end[0] - old[0].start[0], 100)
            self.assertEqual(new[0].jumps, 0)
