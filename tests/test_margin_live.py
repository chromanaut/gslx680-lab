"""Experiment 156. Live interrupted holds and identical-input comparisons."""

from dataclasses import replace
import unittest

from lab import held, live_pairs, margin_live
from lab.baseline import starts
from lab.paths import EXAMPLES


class LiveMarginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = list(starts("margin-lifts-a4"))[1::2]
        cls.columns = [margin_live.compare(s, fs) for s, fs in cls.runs]

    def test_idle_to_expiry(self):
        self.assertEqual(held.SHORT_COMMANDS["z"], "\x0aM")
        idle = list(starts("margin-idle-a4"))
        self.assertEqual([len(fs) for _, fs in idle], [32, 1025] * 2)
        self.assertEqual([s.decision for s, _ in idle], [None, 1041] * 2)
        self.assertFalse(any(f.point or f.snapshot[3] for _, fs in idle for f in fs))

    def test_interrupted_starts(self):
        self.assertEqual([s.decision for s, _ in self.runs], [378, 367, 371])
        self.assertEqual([min(f.polls for f in fs) for _, fs in self.runs], [16331, 15998, 16325])
        self.assertEqual(self.runs[1][0].groups, ({62: 277, 67: 149, 72: 160}, {}, False))
        for columns in self.columns:
            for counts in columns.values():
                self.assertFalse(counts["extra"] or counts["switch"] or counts["bottom"])
        self.assertFalse(any(self.columns[2].values()))

    def test_gentle_return_never_passes_rise(self):
        frames = self.runs[0][1]
        for c in self.columns[0].values():
            self.assertEqual((c["center"], c["center_miss"], c["pulse"]), (320, 320, 0))
        self.assertEqual(margin_live.misses(frames), (0, 320, (31, 17, 12)))
        self.assertEqual(margin_live.misses(frames, "Wait"), (0, 320, (46, 25, 16)))

    def test_normal_return_releases_early(self):
        for name, missed in (("Previous", 42), ("Neighbor64", 52), ("Neighbor18", 37)):
            c = self.columns[1][name]
            self.assertEqual((c["center"], c["center_miss"], c["center_end"]), (386, missed, -missed))
            self.assertEqual((c["center_runs"], c["release"], c["center_start"]), (1, 1, 0))
        frames = self.runs[1][1]
        self.assertEqual(margin_live.misses(frames)[:2], (24, 13))
        last = max(i for i, f in enumerate(frames) if f.point)
        self.assertEqual([f.snapshot[3] for f in frames[last:last + 3]], [1, 1, 0])
        broken = list(frames)
        broken[last + 1] = replace(frames[last + 1], snapshot=(*frames[last + 1].snapshot[:3], 0))
        with self.assertRaisesRegex(ValueError, "tracking or pulse mismatch"):
            live_pairs.verify(broken, tag="z")

    def test_margin_and_approach_interaction_on_lite(self):
        path = EXAMPLES / "gentle-center-a4lite.log.gz"
        _, _, columns, _ = next(margin_live.trials(path, "secondary-gentle"))
        for name, hits, runs in (("Neighbor18", 127, 39), ("Wait64", 335, 9), ("Wait18", 411, 1)):
            c = columns[name]
            self.assertEqual((c["center"] - c["center_miss"], c["center_runs"]), (hits, runs))
