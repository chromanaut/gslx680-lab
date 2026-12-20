import unittest

from lab.lift_rebound import Retry, rebound, replay
from lab.lift_replay import intervals, project, score, trials


def sample(center, neighbor=-500):
    values = [0] * 21
    values[3], values[7], values[17] = neighbor, center, -500
    return values


def lift(support=32):
    retry = Retry(21, 16, support)
    for scan, x in enumerate((-500, -420, -500, -420, -500), 17):
        retry.step(scan, sample(x))
    return retry


class RetryTests(unittest.TestCase):
    def test_original_rebound_and_unrelated_contact(self):
        for other in (None, 0, 20):
            retry = lift()
            values = sample(0)
            if other is not None:
                values[other] = 200
            self.assertEqual(retry.step(22, values), (200 if other == 0 else 0, other == 20))
            self.assertFalse(retry.pending)
            self.assertFalse(retry.confirmed)

    def test_quiet_follow_up_keeps_ordinary_join(self):
        # The first outlier leaves the window on scan 22.
        retry = Retry(21, 16, 32)
        for scan in range(17, 23):
            retry.step(scan, sample(-500 if scan == 17 else -420))
        self.assertEqual(retry.rule.shift[7], 356)
        self.assertFalse(retry.pending)

    def test_reject_inconsistent_or_interrupted_release(self):
        for reason in ("changed", "interrupted", "expired"):
            retry = lift()
            if reason == "expired":
                retry.rule.last_scan = 26
            retry.step(22, sample(0, -200))
            for scan in range(23, 33):
                value = -600 if reason == "changed" and scan <= 28 else -420
                interrupt = reason == "interrupted" and scan == 25
                retry.step(scan, sample(value, -200 if interrupt else -500))
            self.assertFalse(retry.pending)
            self.assertFalse(retry.confirmed)

    def test_late_rebound_needs_current_support(self):
        retry = lift()
        self.assertEqual(retry.step(22, sample(0, -200)), (236, False))
        for scan in range(23, 28):
            retry.step(scan, sample(-420))
        self.assertEqual(retry.confirmed_at, 27)
        self.assertEqual(retry.step(28, sample(0)), (0, False))
        self.assertEqual(retry.step(29, sample(0, -405)), (31, False))
        # Correlated noise can still look like a real touch at the support limit.
        self.assertEqual(retry.step(30, sample(0, -404)), (356, False))
        self.assertEqual(retry.step(31, sample(0)), (0, False))


class RecordedRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(trials(("second-retaps-a4",)))

    def test_delayed_confirmation_and_hold(self):
        _, frames, last = self.cases[3]
        retry = Retry(21, 16, 32)
        for f in frames:
            retry.step(f.scan, f.samples)
        self.assertEqual(retry.confirmed_at, 139)
        self.assertEqual(retry.confirmed[7][0], 518)
        original, result = project(frames), replay(frames, 32)
        self.assertEqual(original.peaks[:-16], result.peaks[:-16])
        self.assertEqual(score(result, *intervals(frames, last)), (True, 16, 1))
        self.assertEqual(min(result.peaks[-16:]), 277)
        self.assertEqual(sum(replay(frames, 64).screen[-16:]), 15)

    def test_rebound_during_recorded_clear_interval(self):
        changed, quiet = rebound(self.cases[3][1])
        self.assertEqual(sum(replay(changed, None).screen[quiet]), 111)
        self.assertFalse(any(replay(changed, 32).screen[quiet]))

    def test_other_short_hold_already_corrected(self):
        _, frames, last = self.cases[4]
        result = replay(frames, 32)
        self.assertEqual(result, project(frames))
        self.assertEqual(result.shifts[7], 429)
        self.assertEqual((frames[-16].peak, result.peaks[-16]), (232, 143))
        self.assertEqual(score(result, *intervals(frames, last)), (True, 15, 1))
