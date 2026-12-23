"""Experiment 132. Fixed errors across one- and two-finger gestures."""

from collections import Counter
import unittest

from lab import live_pairs, mixed_peaks, mixed_traces as traces
from lab.single_recovery import Single


class MixedTraceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cases = list(traces.trials())

    def test_pairs_and_ids(self):
        flat = [(name, scores) for name, mask, scores in self.cases if mask != "full"]
        self.assertEqual(len(flat), 24)
        for rule, pairs, switches in zip(traces.RULES, (1432, 2187, 2189), (4, 2, 0), strict=True):
            total = sum((scores[rule] for _, scores in flat), Counter())
            self.assertEqual((total["reference"], total["pairs"]), (2514, pairs))
            self.assertEqual((total["switches"], total["cancels"]), (switches, 20))
            self.assertEqual((total["single"], total["single reported"]), (3456, 3127))
            self.assertEqual(total["added split"], 0)
            self.assertEqual([(name, scores[rule]["raw split"]) for name, scores in flat
                              if scores[rule]["raw split"]], [("96/1", 1), ("96/2", 168)])
        self.assertEqual([name for name, scores in flat if scores["Independent"]["switches"]],
                         ["two-finger-touch/409", "peaks-touch/273"])
        total = sum((scores["Track"] for _, scores in flat), Counter())
        self.assertEqual((total["immediate"], total["delayed"], total["never"]), (11, 2, 1))
        self.assertEqual([scores["Track"]["delay samples"] for _, scores in flat
                          if scores["Track"]["delayed"]], [8, 1])
        self.assertEqual(total["passes with clean reference"], 190)
        self.assertEqual(total["insufficient support"], 104)
        self.assertEqual(total["one corrected peak"], 11)

    def test_full_pressure_patterns(self):
        full = [scores for _, mask, scores in self.cases if mask == "full"]
        self.assertEqual(len(full), 6)
        for rule in traces.RULES:
            total = sum((scores[rule] for scores in full), Counter())
            self.assertEqual(total, Counter({"single": 2299, "single reported": 2297, "single raw": 483}))

    def test_stationary_finger_becomes_the_reference(self):
        name = "motion-touch/342"
        rows = next(rows for key, rows in traces.traces() if key == name)
        mask = traces.footprints(rows)[0]
        data = traces.masked(rows, mask)
        model = Single(tuple(range(141)), 16)
        for i, raw in enumerate(data[:-2]):
            result = model.report(i + 17, raw)
            if i >= traces.PREFIX:
                self.assertEqual(result.screen, i >= traces.PREFIX + 62)
        self.assertEqual(model.reference.anchor, data[traces.PREFIX + 61][:140])
        score = next(scores["Track"] for key, m, scores in self.cases if key == name and m == sorted(mask))
        self.assertEqual((score["reference"], score["pairs"]), (280, 0))
        self.assertEqual(score["passes with clean reference"], 176)

    def test_spikes_advance_only_the_join_sample(self):
        for channel in (57, 73, 77):
            clean = traces.onset(channel, inject=False)
            spike = traces.onset(channel, inject=True)
            self.assertEqual([len(p.report[0]) for p in clean[:3]], [1, 1, 2])
            self.assertEqual([len(p.report[0]) for p in spike[:3]], [1, 2, 2])
            self.assertEqual(clean[0], spike[0])
            self.assertEqual(clean[2:], spike[2:])

    def test_preserve_lite_recoveries(self):
        added = 0
        for _, (start, frames) in mixed_peaks.held_rounds():
            rows = [f.samples for f in frames]
            tracked = traces.tracked(rows)
            self.assertTrue(tracked == mixed_peaks.replay(rows, "Independent"))
            counts = live_pairs.compare(start, frames, tracked)
            self.assertEqual((counts["drops"], counts["unexpected_pair"]), (0, 0))
            added += counts["pairs"] - live_pairs.compare(start, frames, live_pairs.verify(frames))["pairs"]
        self.assertEqual(added, 428)
