"""Bound retry lifetime and check published contacts, IDs and release pulses."""

import unittest

from lab import reference_retry as retry
from lab.baseline import starts
from lab.live_pairs import RETURN
from lab.reference_window import coverage


class ReferenceRetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.gentle, cls.normal, cls.clear = [f for _, f in list(starts("margin-lifts-a4"))[1::2]]
        cls.rows = [f.samples for f in cls.gentle]
        cls.lite = list(starts("gentle-center-a4lite"))[7][1]

    def test_one_hold_or_two_reports(self):
        for frames, skip, first, second, last, hits in (
                (self.gentle, 6, 571, 575, 910, (0, 320, 319)),
                (self.lite, 2, 605, 607, 1008, (1, 403, 401))):
            rows = [f.samples for f in frames]
            expected = [[(first, first)], [(first, first), (second, last)], [(second + 1, last)]]
            for rule, intervals, count in zip(retry.RULES, expected, hits, strict=True):
                out = retry.replay(rows, skip, rule)
                self.assertEqual(retry.spans(frames, out), intervals)
                self.assertEqual(coverage(frames, out).hits, count)
                if rule == "Confirm":
                    start = second + 1 - frames[0].scan
                    end = last - frames[0].scan
                    self.assertFalse(any(o.pulse for o in out[RETURN:start]))
                    self.assertEqual([o.pulse for o in out[end:end + 3]], [True, True, False])
                    ids = {tuple(i for i, _ in o.report[0]) for o in out[start:end + 1]}
                    self.assertEqual(ids, {(1,)})

    def test_age_counts_from_oldest_quiet_scan(self):
        # Repeating the dip puts the second crossing 32 or 33 scans after 545.
        i = 572 - 17
        for delay, expected in ((2, [(571, 571), (577, 586)]), (3, [(571, 571)])):
            rows = self.rows[:i] + [self.rows[i]] * delay + self.rows[i:585 - 17]
            out = retry.replay(rows, 6, "Retry")
            self.assertEqual(retry.spans(self.gentle[:len(rows)], out), expected)

    def test_no_third_admission_or_retry_after_continuation(self):
        for scans, expected in (([571, 572] * 3, [(571, 571), (573, 573)]),
                                ([575, 576, 572, 575], [(571, 572)])):
            rows = self.rows[:571 - 17] + [self.rows[i - 17] for i in scans]
            out = retry.replay(rows, 6, "Retry")
            self.assertEqual(retry.spans(self.gentle[:len(rows)], out), expected)

    def test_raw_point_or_home_clears_the_retry(self):
        for electrode in (67, 140):
            rows = self.rows[:580 - 17]
            row = list(rows[572 - 17])
            row[electrode] = 300
            rows[572 - 17] = tuple(row)
            for rule in ("Retry", "Confirm"):
                out = retry.replay(rows, 6, rule)
                points, home, _ = out[572 - 17].report
                self.assertEqual((bool(points), home), (electrode == 67, electrode == 140))
                self.assertFalse(any(o.pulse for o in out[574 - 17:]))

    def test_short_taps_and_release(self):
        for ordinary in (False, True):
            for length in (1, 2, 3):
                rows = retry.short_tap(self.gentle, length, ordinary=ordinary)
                for rule in retry.RULES:
                    tail = retry.replay(rows, 4, rule)[-length - 4:]
                    delay = int(rule == "Confirm" and not ordinary)
                    down = [False] * delay + [True] * (length - delay) + [False] * 4
                    self.assertEqual([bool(o.report[0]) for o in tail], down)
                    self.assertEqual([o.pulse for o in tail],
                                     [a or b for a, b in zip([False] + down, down)])

    def test_unaffected_controls(self):
        for frames in (self.normal, self.clear):
            rows = [f.samples for f in frames]
            once = retry.replay(rows, 6, "Once")
            for rule in ("Retry", "Confirm"):
                self.assertEqual(retry.replay(rows, 6, rule), once)
        for rule in retry.RULES:
            self.assertEqual(tuple(retry.false_holds(6, rule)), (12, 12))
