"""Experiment 173. Wide support must preserve the visible finger and release."""

import unittest

from lab import confirmed_retry, mixed_wide, pair_shape
from lab.baseline import starts


class MixedWideTests(unittest.TestCase):
    def test_confirmed_pair_and_ids(self):
        start, frames = list(starts("secondary-pairs-a4lite"))[1::2][4]
        before, after, diff = mixed_wide.score("held", "secondary-pairs", 5, frames, start)
        self.assertEqual((before["both"], before["mixed"], before["pair_gaps"]), (136, 237, 237))
        self.assertEqual((after["both"], after["delay"], after["pair_gaps"]), (373, 1, 0))
        self.assertEqual(+diff, {"changed": 237, "pair_gain": 237})
        self.assertFalse(after["id_changes"] or after["switches"] or after["late_lifts"])

    def test_clear_reference_is_diagnostic_only(self):
        runs = list(starts("retry-lifts-a4lite"))[1::2]
        for n, missed in ((3, 139), (4, 180)):
            start, frames = runs[n - 1]
            before, after, diff = mixed_wide.score("held", "retry-lifts", n, frames, start)
            self.assertEqual((before["mixed"], after["mixed"], after["cue_only"]), (missed,) * 3)
            self.assertEqual(after["active_anchor"], missed)
            self.assertFalse(+diff)
        # A fragmented gentle hold remains a single-finger sequence.
        rows = [f.samples for f in runs[0][1]]
        self.assertEqual(mixed_wide.replay(rows), list(confirmed_retry.predictions(rows)))

    def test_disturbance_and_broken_confirmation(self):
        _, rows, start, end = next(case for case in pair_shape.challenges() if case[0] == "Local")
        before, after = mixed_wide.compare(rows)
        self.assertEqual([i for i, o in enumerate(after) if len(o.report[0]) == 2], [start + 3])
        self.assertEqual(before[start + 3].report[0][0], after[start + 3].report[0][0])
        self.assertTrue(after[end].pulse)
        self.assertFalse(after[end + 1].pulse)
        # Showing only the bottom finger in between must break confirmation.
        changed = rows[:start + 3] + [rows[start]] + rows[start + 3:]
        self.assertFalse(any(len(o.report[0]) == 2 for o in mixed_wide.replay(changed)))

    def test_pair_timing(self):
        measured = mixed_wide.timing([True] * 5 + [False, True, True, False],
                                     [False, True, False, True, False, False, False, False, False])
        self.assertEqual(+measured, {"joins": 2, "delayed": 1, "delay": 1, "pair_gaps": 1,
                                     "early_lifts": 1, "early": 1, "missed_joins": 1, "missed_scans": 2})
        late = mixed_wide.timing([True, False, False], [True, True, False])
        self.assertEqual(+late, {"joins": 1, "late_lifts": 1, "outside": 1})
