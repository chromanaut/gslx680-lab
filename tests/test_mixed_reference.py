"""Experiment 174. Only the second-point check may retain a quiet reading."""

import unittest

from lab import clear_reference, mixed_reference, pair_shape
from lab.baseline import starts
from lab.distant_probe import grid
from lab.rise_probe import proposal
from lab.single_recovery import Report


class MixedReferenceTests(unittest.TestCase):
    blank = Report(False, False, False, None)
    visible = Report(True, True, False, (20, 20))
    quiet = grid(62)
    shifts = tuple(-x for x in quiet)
    suspect = proposal(quiet, {62: 116})

    def test_suspect_and_release(self):
        for rule in ("Margin", "Cluster", "Quiet"):
            check = mixed_reference.Held(rule)
            clear, raised = self.quiet[:140], self.suspect[:140]
            check.advance(self.quiet, self.shifts, self.blank, clear)
            # Only Cluster needs neighboring rises on this initial blank scan.
            selected = check.advance(self.suspect, self.shifts, self.blank, raised)
            self.assertEqual(selected, raised if rule == "Cluster" else clear)
            check.advance(self.suspect, self.shifts, self.visible, raised)
            selected = check.advance(self.suspect, self.shifts, self.blank, raised)
            self.assertEqual(selected, clear if rule == "Quiet" else raised)
            below = proposal(self.quiet, {62: 115})
            self.assertEqual(check.advance(below, self.shifts, self.blank, below[:140]), below[:140])

    def test_correction_and_home_break_history(self):
        changed = proposal(self.shifts, {67: 1})
        for shifts, result in ((changed, self.visible), ((0,) * 141, self.blank),
                               (self.shifts, self.blank._replace(home=True))):
            check = mixed_reference.Held("Quiet")
            check.advance(self.quiet, self.shifts, self.blank, self.quiet[:140])
            check.current = object()
            new = self.suspect[:140]
            self.assertEqual(check.advance(self.suspect, shifts, result, new), new)
            self.assertIsNone(check.prior)
            self.assertEqual(check.advance(self.suspect, self.shifts, self.visible, new), new)

    def test_false_pair_beside_bottom_finger(self):
        # Four shifted cells rise for two scans before the visible touch.
        cases = (case for case in pair_shape.challenges() if case[0] == "Local")
        inputs = zip(clear_reference.disturbances(), cases, strict=True)
        _, rows, start, end = next(case for (key, _), case in inputs if key == (4, 4, 320, 2, 0))
        for rule, outputs in mixed_reference.variants(rows):
            paired = [i - start for i, o in enumerate(outputs) if len(o.report[0]) == 2]
            self.assertEqual(paired, [] if rule == "Wide" else [3])
            self.assertTrue(outputs[end].pulse)
            self.assertFalse(outputs[end + 1].pulse)

    def test_replay_missed_joins(self):
        for name, n, targets, gains, unsupported, timing in (
            ("slow-pairs", 2, 189, (0, 157, 0, 157), 25, (1, 0, 32)),
            ("retry-lifts", 4, 180, (0, 0, 0, 63), 20, (55, 48, 14)),
        ):
            start, frames = list(starts(name + "-a4lite"))[1::2][n - 1]
            results = dict(mixed_reference.score("held", name, n, frames, start))
            expected = dict(zip(("Wide", "Margin", "Cluster", "Quiet"), gains, strict=True))
            self.assertEqual(results.keys(), expected.keys())
            for rule, counts in results.items():
                with self.subTest(name=name, rule=rule):
                    self.assertEqual(counts["targets"], targets)
                    for key in ("recovered", "pair_gain", "changed"):
                        self.assertEqual(counts[key], expected[rule])
                    self.assertFalse(counts["id_changes"] or counts["switches"] or counts["relabel"])
                    self.assertFalse(counts["outside"] or counts["before_return"])
            self.assertEqual(results["Wide"]["active_anchor"], targets)
            quiet = results["Quiet"]
            self.assertEqual(quiet["active_anchor"], 0)
            self.assertEqual(quiet["unsupported"], unsupported)
            self.assertEqual(quiet["eligible_miss"], targets - expected["Quiet"] - unsupported)
            self.assertEqual((quiet["delay"], quiet["pair_gaps"], quiet["early"]), timing)
