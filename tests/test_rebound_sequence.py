"""Experiment 170. Two consecutive weak rises can also confirm a false press."""

import unittest
from itertools import islice

from lab import confirmed_retry, neighbor_baseline, neighbor_gates, rebound_sequence as sequence
from lab.baseline import starts
from lab.rebound_shape import DEPTHS, rebound
from lab.short_taps import score


FLAT = [(0,) * 141] * 21


def trial(pulse):
    return rebound(FLAT, DEPTHS[1], "two-step", pulse)


class ReboundSequenceTests(unittest.TestCase):
    def test_lite_tap_and_release(self):
        runs = list(starts("retry-lifts-a4lite"))[1::2]
        _, frames = runs[1]
        rows = [f.samples for f in frames]
        first = 552
        trace = list(sequence.sequence(rows, first, (72, 62, 77, 67), 82))
        self.assertEqual([s[1] for s in trace], [185, 369, 381, 386])
        self.assertEqual([s[-1] for s in trace], [17, 20, 20, 7])
        self.assertEqual(trace[-1][3], (1, -9, 0, -16))
        repeat = list(sequence.sequence(rows, first, (72, 62, 77, 67), 82, model=sequence.Repeat()))
        self.assertEqual(trace[:3], repeat[:3])
        self.assertEqual(repeat[-1][-1], 27)
        before = list(confirmed_retry.predictions(rows))
        after = sequence.replay(rows)
        left, right, a, b = neighbor_gates.tap(frames, "retry-lifts", 2)
        self.assertEqual(score(after[left:right], a, b), (2, 1, 0, 0, 2, -3))
        self.assertEqual(neighbor_gates.compare(frames, before, after),
                         {"changed": 3, "pulse_diff": 3, "added": 2})
        self.assertEqual([o.pulse for o in after[first - 17:first - 17 + 6]],
                         [False, False, True, True, True, False])
        self.assertEqual([after[i - 17].report[0][0][0] for i in (554, 555)], [1, 1])
        # A continuing hold and the later mixed pair keep the original policy.
        rows = [f.samples for f in runs[3][1]]
        self.assertEqual(sequence.replay(rows), list(confirmed_retry.predictions(rows)))

    def test_same_witness_and_one_scan_deadline(self):
        for pulse, expected in (
            ((0, 20), set()), ((0, 19, 20), set()), ((0, 20, 19), set()),
            ((0, 20, 20), {2}), ((0, 20, 20, 20), {2}), ((0, 0, 20, 20), set()),
            ((0, 24), {1}), ((0, 20, 24), {2}),
        ):
            with self.subTest(pulse=pulse):
                self.assertEqual(sequence.presses(sequence.replay(trial(pulse))), expected)
        rows = trial((0, 20, 20))
        self.assertFalse(sequence.presses(list(confirmed_retry.predictions(rows))))
        # Cell 52 neighbors both 62 and 67. A different leader must start over.
        switched = list(rows)
        row = list(rows[11])
        row[67] = 60
        switched[11] = tuple(row)
        self.assertFalse(sequence.presses(sequence.replay(switched)))
        for index in (10, 11):
            for channel in (66, 140):
                changed = list(rows)
                row = list(rows[index])
                if channel == 66:
                    row[52], row[66] = 0, 20
                else:
                    row[140] = 300
                changed[index] = tuple(row)
                self.assertFalse(any(o.report[0] for o in sequence.replay(changed)))

    def test_recorded_background_and_sustained_rise(self):
        window = next(islice(neighbor_baseline.windows("a4lite"), 3, None))
        counts = sequence.sweep([("a4lite", 4, window)])
        self.assertEqual(sum(c["trials"] for c in counts.values()), 40)
        self.assertGreater(counts["double"]["new"], 0)
        self.assertEqual(counts["single"]["new"], 0)
        self.assertGreater(counts["sustained"]["new"], 0)

    def test_retry_and_strong_contacts_keep_their_timing(self):
        for name, rows in confirmed_retry.timing_cases():
            with self.subTest(case=name):
                self.assertEqual(sequence.replay(rows), list(confirmed_retry.predictions(rows)))
