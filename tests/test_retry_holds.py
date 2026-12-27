"""Experiment 178. Keep the hold protocol and the distinction between gaps and late points."""

import unittest

from lab import held, live_pairs, retry_holds
from lab.baseline import starts
from lab.paths import EXAMPLES


class RetryHoldsTests(unittest.TestCase):
    def test_protocol(self):
        mode = "retry-holds"
        self.assertEqual(held.MODES[mode], "j")
        self.assertEqual(live_pairs.LIFT_ROUNDS[mode], ("gentle", "normal", "normal", "gentle"))
        for label, cue in (("gentle", "Hold gently"), ("normal", "Hold normally")):
            self.assertEqual(live_pairs.lift_actions(label),
                             {64: "Tap bottom", 224: "Lift all", 384: cue, 750: "Slow lift center"})

    def test_original_hold(self):
        path = EXAMPLES / "retry-lifts-a4lite.log.gz"
        (label, c, active, runs, missed, _, _), = retry_holds.trials(path, "retry-lifts")
        self.assertEqual((label, active), ("gentle", [(548, 945)]))
        self.assertEqual(runs, [(549, 553), (560, 575), (579, 579), (586, 586), (588, 935), (938, 943)])
        self.assertEqual((c["hold_hits"], c["gaps"], c["low"], c["unsupported"]), (377, 18, 9, 12))
        self.assertEqual((len(missed), min(r.gap for r in missed.values())), (21, 2))
        self.assertEqual((c["center_end"], c["new"]), (-2, 0))

    def test_clear_starts(self):
        runs = list(starts("retry-holds-idle-a4lite"))
        self.assertEqual([len(fs) for _, fs in runs], [32, 1025] * 2)
        for _, frames in runs:
            self.assertTrue(all(f.retry == 0x100 and not f.point and not f.snapshot[3] for f in frames))

    def test_repeated_holds(self):
        rounds = list(retry_holds.trials(EXAMPLES / "retry-holds-a4lite.log.gz"))
        self.assertEqual([t.label for t in rounds], ["gentle", "normal", "normal", "gentle"])
        fields = ("hold_hits", "hold_scans", "runs", "gaps", "center_end", "raw", "five_hits", "five_runs")
        self.assertEqual([tuple(t.counts[k] for k in fields) for t in rounds], [
            (6, 358, 5, 24, -207, 6, 6, 5),
            (394, 394, 1, 0, 0, 357, 357, 7),
            (390, 395, 2, 4, -1, 390, 390, 2),
            (333, 349, 3, 4, -17, 328, 328, 4),
        ])
        for trial in rounds:
            c = trial.counts
            self.assertEqual((c["new"], c["late"], c["extra"], c["release"]), (0, 0, 0, c["runs"]))
        first, _, third, last = rounds
        self.assertEqual(first.reference, [(559, 916)])
        self.assertEqual(first.runs, [(680, 681), (684, 684), (690, 690), (704, 704), (709, 709)])
        self.assertEqual(first.counts["crossing"], (48, 318))
        self.assertEqual(first.counts["raw_range"], (180, 182))
        self.assertEqual(first.counts["unsupported"], 352)
        self.assertEqual(min(r.peak for r in first.missed.values()), 289)
        self.assertEqual(third.counts["low"], 5)
        self.assertEqual(last.reference, [(565, 909), (916, 919)])
        self.assertTrue(last.missed[565].provisional)
        self.assertEqual(last.counts["unsupported"], 15)
