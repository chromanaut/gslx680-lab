"""Experiment 175. Check the timing of support for a new second point."""

import unittest

from lab import clear_reference, false_pairs, mixed_arrival
from lab.baseline import starts
from lab.distant_probe import grid
from lab.rise_probe import proposal
from lab.single_recovery import Report


class ArrivalTests(unittest.TestCase):
    def test_same_eligible_neighbor(self):
        before = {52: 24, 57: 23}
        self.assertTrue(mixed_arrival.overlap([52], before, before))
        self.assertFalse(mixed_arrival.overlap([57], before, before))
        self.assertFalse(mixed_arrival.overlap([52, 57], before, {52: 23, 57: 24}))

    def test_visible_run_and_reset(self):
        blank = Report(False, False, False, None)
        visible = Report(True, True, False, (10, 10))
        clear = grid(62)
        shifts = tuple(-v for v in clear)
        raised = proposal(clear, {62: 240, 52: 24})
        for applied, result in ((shifts, blank._replace(home=True)), (proposal(shifts, {62: 1}), visible)):
            check = mixed_arrival.Arrival("Either")
            check.advance(clear, shifts, blank, clear[:140])
            check.advance(raised, shifts, blank, raised[:140])
            check.advance(grid(contact=(7,)), shifts, visible, raised[:140])
            self.assertEqual(check.before[52], 24)
            check.streak = 2
            check.current = object()
            check.advance(raised, applied, result, raised[:140])
            self.assertIsNone(check.before)
            self.assertEqual(check.streak, 0)

    def test_disturbance_timing(self):
        for level, longer, before, either in (
            (0, False, [], []),
            (23, False, [], []),
            (24, False, [3], [3]),
            (0, True, [], [4, 5, 6, 7]),
            (24, True, [3, 4, 5, 6, 7], [3, 4, 5, 6, 7]),
        ):
            cases = mixed_arrival.extended(level, longer)
            _, rows, start, end = next(case for case in cases if case[0] == "Local")
            expected = {"Quiet": list(range(3, 8 if longer else 4)), "Before": before, "Either": either}
            for rule, outputs in mixed_arrival.variants(rows):
                pairs = [i - start for i, o in enumerate(outputs) if len(o.report[0]) == 2]
                self.assertEqual(pairs, expected[rule])
                self.assertTrue(outputs[end].pulse)
                self.assertFalse(outputs[end + 1].pulse)

    def test_early_touch_precedes_pair_logic(self):
        cases = (c for c in mixed_arrival.extended(24, False) if c[0] == "Local")
        inputs = zip(clear_reference.disturbances(), cases, strict=True)
        case = next(c for (key, _), c in inputs if key == (4, 4, 151, 1, 0))
        _, rows, start, _ = case
        for _, outputs in mixed_arrival.variants(rows, include_retry=True):
            self.assertTrue(outputs[start - 1].extra)
            self.assertEqual(len(outputs[start - 1].report[0]), 1)
        with self.assertRaisesRegex(ValueError, "before the visible finger"):
            false_pairs.stress(cases=lambda: [case], model=mixed_arrival.variants)
        results = false_pairs.stress(cases=lambda: [case], model=mixed_arrival.variants, score_early=True)
        for counts in results.values():
            self.assertEqual((counts["early"], counts["false_after_early"]), (1, 1))

    def test_hidden_finger_first(self):
        start, frames = list(starts("retry-lifts-a4lite"))[1::2][3]
        results, trace = mixed_arrival.score("held", "retry-lifts", 4, frames, start)
        self.assertEqual(trace["new"]["same"], 2)
        self.assertEqual(trace["tracked"]["same"], 61)
        self.assertEqual(trace["eligible"]["same"], 97)
        self.assertEqual(trace["unsupported"]["same"], 13)
        for counts in results.values():
            self.assertEqual(counts["recovered"], 63)
            self.assertFalse(counts["changed"])

    def test_simultaneous_onset(self):
        start, frames = list(starts("secondary-pairs-a4lite"))[1::2][3]
        results, _ = mixed_arrival.score("held", "secondary-pairs", 4, frames, start)
        for rule, delay in (("Quiet", 1), ("Before", 6), ("Either", 3)):
            counts = results[rule]
            self.assertEqual((counts["delay"], counts["both"]), (delay, 389 - delay))
            self.assertEqual(counts["pair_loss"], delay - 1)
            self.assertFalse(counts["id_changes"] or counts["switches"] or counts["relabel"])
