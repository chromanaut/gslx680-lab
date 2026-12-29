"""Experiment 189. Losing a clear scan and missing its interrupt are different."""

import unittest

from lab import swipe_delivery as replay
from lab.baseline import starts_from_log
from lab.paths import EXAMPLES
from lab.slow_lifts import Output


DOWN = Output(([(1, (320, 480))], False, False), True, False)
LIFT = Output(([], False, False), True, False)
QUIET = LIFT._replace(pulse=False)


class SwipeDeliveryTests(unittest.TestCase):
    def test_timeout_controls_read_first_clear(self):
        controls = list(replay.timeout_controls())
        self.assertEqual([(n, scans) for _, n, scans, _ in controls], [(128, 1)] * 3)
        self.assertEqual(max(us for _, _, _, us in controls), 32609)

    def test_single_scan_tap(self):
        reports = [DOWN, LIFT, DOWN, LIFT, QUIET]
        self.assertEqual(replay.boundary(reports, 2), "separate")
        self.assertEqual(replay.boundary(reports, 2, skip=1), "joined")
        self.assertEqual(replay.boundary(reports, 2, skip=1, alternate=True), "cancel")
        self.assertEqual(replay.boundary(reports, 2, alternate=True), "separate")

    def test_timeout_can_still_read_second_clear(self):
        reports = [DOWN, LIFT, QUIET, DOWN, LIFT, QUIET]
        self.assertEqual(replay.observe(reports, skip=1), [(0, "lift"), (3, "lift")])
        self.assertEqual(replay.observe(reports, skip=1, alternate=True), [(0, "lift"), (3, "lift")])

    def test_invalid_delivery(self):
        with self.assertRaisesRegex(ValueError, "no final release"):
            replay.observe([DOWN, LIFT], skip=1)
        with self.assertRaisesRegex(ValueError, "first clear"):
            replay.observe([DOWN, QUIET])
        with self.assertRaisesRegex(ValueError, "missing active"):
            replay.observe([DOWN._replace(pulse=False), LIFT])
        with self.assertRaisesRegex(ValueError, "missing initial"):
            replay.boundary([QUIET, DOWN, LIFT], 1)

    def test_lite_idle(self):
        starts = list(starts_from_log(EXAMPLES / "swipe-delivery-idle-a4lite.log.gz", expected="retry-idle"))
        frames = [f for _, rows in starts[1::2] for f in rows]
        self.assertEqual(len(frames), 2050)
        self.assertEqual(max(f.screen_peak for f in frames), 43)
        self.assertFalse(any(f.snapshot[-1] for f in frames))

    def test_lite_recording_and_weakest_return(self):
        glides, taps = replay.recorded(log=lambda *args: None)
        self.assertEqual(len(glides), 4)
        self.assertEqual([max(tap[0][:140]) for tap in taps], [490, 221, 491, 459])
        # Window 5 has one extra weak point. Keep the measured window 3 tap.
        counts = replay.score(replay.lite_inputs([glides[2]], [taps[1]]))
        for gap in range(1, 8):
            with self.subTest(gap=gap):
                self.assertEqual(counts["Motion", "first", gap, "joined"], int(gap == 1))
                self.assertEqual(counts["rise-90", "first", gap, "separate"], 1)
                self.assertEqual(counts["rise-90", "second", gap, "joined"], int(gap <= 2))
                self.assertEqual(counts["rise-90", "alternate", gap, "cancel"], int(gap <= 2))
