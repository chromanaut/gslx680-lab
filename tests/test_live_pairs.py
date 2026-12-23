"""Reproduce Experiment 130 on the Lite’s live sensor recordings."""

from dataclasses import replace
import unittest

from lab import held, live_pairs
from lab.baseline import starts
from lab.paths import EXAMPLES


class LivePairTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rounds = list(starts("secondary-pairs-a4lite"))[1::2]
        cls.results = [live_pairs.verify(fs) for _, fs in cls.rounds]
        cls.counts = [live_pairs.compare(s, fs, predictions)
                      for (s, fs), predictions in zip(cls.rounds, cls.results, strict=True)]

    def test_idle_through_expiry(self):
        runs = list(starts("secondary-idle-a4lite"))
        self.assertEqual([len(frames) for _, frames in runs], [32, 1025] * 2)
        self.assertEqual([s.decision for s, _ in runs], [None, 1041] * 2)
        self.assertFalse(any(f.point or f.snapshot[-1] for _, frames in runs for f in frames))

    def test_held_starts_and_releases(self):
        self.assertEqual(held.SHORT_COMMANDS["x"], "\x0aS")
        self.assertEqual([s.rule.paused for s, _ in self.rounds], [False, True, False, True, True, True])
        self.assertEqual([len(fs) for _, fs in self.rounds], [1025] * 6)
        self.assertEqual(min(f.polls for _, fs in self.rounds for f in fs), 15327)
        for _, frames in self.rounds:
            self.assertFalse(any(f.home or f.snapshot[2] & 256 for f in frames))
            last = max(i for i, f in enumerate(frames) if f.point)
            self.assertEqual([f.snapshot[3] for f in frames[last:last + 3]], [1, 1, 0])
        self.assertEqual([(c["single"], c["one_peak"]) for c in self.counts[:2]], [(228, 228), (233, 234)])
        self.assertFalse(any(c["unexpected_pair"] for c in self.counts))

    def test_pair_paths_and_drops(self):
        pairs = self.counts[2:]
        self.assertEqual([c["reference"] for c in pairs], [394, 389, 374, 368])
        self.assertEqual([c["pairs"] for c in pairs], [394, 374, 136, 192])
        self.assertEqual([c["raw_pairs"] for c in pairs], [0, 374, 0, 0])
        self.assertEqual([c["guarded"] for c in pairs], [0, 0, 136, 192])
        self.assertEqual([c["mixed"] for c in pairs], [0, 15, 237, 176])
        self.assertEqual([c["drops"] for c in pairs], [0, 3, 15, 22])

    def test_left_id_when_both_reported(self):
        for frames, left_id in zip(self.results[2:], (1, 2, 1, 1), strict=True):
            points = [p.report[0] for p in frames[live_pairs.RETURN:]]
            self.assertEqual({min(pair, key=lambda item: item[1][0])[0]
                              for pair in points if len(pair) == 2}, {left_id})
            self.assertEqual([pair for pair in points if pair][-1][0][0], left_id)

    def test_bad_release_fails(self):
        _, frames = self.rounds[0]
        changed = list(frames)
        i = max(i for i, f in enumerate(frames) if f.point) + 1
        changed[i] = replace(frames[i], snapshot=(*frames[i].snapshot[:3], 0))
        with self.assertRaisesRegex(ValueError, "tracking or pulse mismatch"):
            live_pairs.verify(changed)
