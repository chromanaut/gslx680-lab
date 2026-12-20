import unittest

from lab.lift_replay import Candidate, intervals, project, score, trials


def drop(strict, varying, *, local=True):
    rule = Candidate(21, 16, 96, local)
    for scan in range(17, 22):
        samples = [0] * 21
        for i in strict:
            samples[i] = -500
        for i in varying:
            samples[i] = -500 if scan % 2 else -420
        rule.step(scan, samples)
    return rule


class LiftReplayTests(unittest.TestCase):
    def test_two_original_neighbors_required(self):
        # Center channel 67 borders 63 and 77. Channel 62 borders 67 and 77
        # but cannot count 67 when it only qualified under the wider rule.
        rule = drop([3, 17], [7, 2, 20])
        self.assertEqual(rule.state, 21)
        self.assertEqual(rule.shift[7], 356)
        self.assertEqual(rule.shift[2], 0)
        self.assertEqual(rule.shift[20], 0)
        self.assertEqual(drop([3, 20], [7]).shift[7], 0)

    def test_expansion_preserves_limit_and_strict_follow_up(self):
        rule = drop([i for i in range(13) if i != 7], [7])
        self.assertEqual(rule.state, 21)
        self.assertEqual(sum(map(bool, rule.shift)), 12)
        self.assertEqual(rule.shift[7], 0)
        # Channel 67 first meets the wider limit on the follow-up scan.
        rule = Candidate(21, 16, 96, True)
        for scan, value in enumerate((0, -500, -420, -500, -420, -500), 17):
            samples = [0] * 21
            samples[3] = samples[17] = -500
            samples[7] = value
            rule.step(scan, samples)
        self.assertEqual(rule.state, 21)
        self.assertEqual(rule.shift[7], 0)

    def test_transient_can_create_a_false_touch(self):
        # A wider global rule can commit on two unstable channels alone.
        for local, expected in ((False, 356), (True, 0)):
            rule = drop([], [3, 17], local=local)
            self.assertEqual(rule.step(22, [0] * 21), expected)
        # Two genuine drops still cannot prove a neighbor will stay low.
        samples = [0] * 21
        samples[3] = samples[17] = -500
        self.assertEqual(drop([3, 17], [7]).step(22, samples), 356)
        self.assertEqual(drop([3, 17], []).step(22, samples), 0)

    def test_following_hold_and_last_tap_scan(self):
        cases = list(trials(("second-retaps-a4",)))
        _, frames, last = cases[3]
        timing = intervals(frames, last)
        original = project(frames)
        nearby = project(frames, 96, True)
        self.assertEqual((original.state, nearby.state), (129, 129))
        self.assertEqual((original.shifts[7], nearby.shifts[7]), (0, 518))
        self.assertEqual(score(original, *timing), (True, 7, 2))
        self.assertEqual(score(nearby, *timing), (True, 16, 1))
        self.assertEqual(min(nearby.peaks[-16:]), 277)
        _, frames, last = cases[6]
        (_, end), _ = intervals(frames, last)
        self.assertEqual(frames[end - 1].scan, 797)
        self.assertEqual(project(frames, 96).peaks[end - 1], 159)
        self.assertEqual(project(frames, 96, True).peaks[end - 1], 195)

    def test_unresolved_retap_does_not_consume_the_next_hold(self):
        _, frames, last = list(trials(("short-retaps-a4",)))[8]
        self.assertEqual(score(project(frames), *intervals(frames, last)), (None, 16, 1))
