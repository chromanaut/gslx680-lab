import unittest

from lab.baseline import starts
from lab.retap_confirm import RULES, disturbances, inject, replay
from lab.short_gap import MISS, SPLIT, replay as control


def trial(name, n):
    return list(starts(name))[n]


class ConfirmationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.miss = trial("neighborhood-touch-a4", 4)
        cls.split = trial("second-retaps-a4", 4)

    def test_ordinary_path_is_independent(self):
        for start, frames in (self.miss, self.split, trial("combined-touch", 1)):
            original = control(start, frames)
            variants = replay(start, frames)
            self.assertEqual(variants["Five"], original)
            for result in variants.values():
                self.assertEqual(result.home, original.home)
                self.assertEqual(result.state, original.state)
                self.assertEqual(result.shifts, original.shifts)
                for peak, ordinary in zip(result.peaks, original.peaks, strict=True):
                    if ordinary >= 180:
                        self.assertEqual(peak, ordinary)

    def test_miss_and_split(self):
        start, frames = self.miss
        i = next(i for i, f in enumerate(frames) if f.scan == 140)
        miss, split = replay(start, frames), replay(*self.split)
        for rule in RULES[1:]:
            result = miss[rule]
            self.assertEqual(result.peaks[i:i + 4], (501, 525, 517, 498))
            self.assertFalse(any(result.screen[:i] + result.screen[i + 4:i + 28]))
            self.assertTrue(all(split[rule].screen[-16:]))

    def test_weak_ends_and_two_extra_onsets(self):
        for name, n, scan, peak in (
                ("neighborhood-touch-a4-higher", 1, 479, 196),
                ("follow-touch-a4", 1, 320, 247),
                ("second-retaps-a4", 5, 257, 183),
                ("second-retaps-a4", 6, 130, 182)):
            start, frames = trial(name, n)
            i = next(i for i, f in enumerate(frames) if f.scan == scan)
            result = replay(start, frames)
            self.assertEqual(result["Fourth"].peaks[i], peak)
            if n in (5, 6):
                self.assertFalse(result["Positive"].screen[i])

    def test_rebound_matrix(self):
        actual = {}
        for name, (start, frames) in ((MISS, self.miss), (SPLIT, self.split)):
            for label, changed, span in disturbances(name, start, frames):
                result = replay(start, changed)
                actual[label] = tuple(sum(result[r].screen[span]) for r in RULES)
                if label == "Partial pair, 0 extra":
                    active = result["Third"].screen
                    self.assertEqual([f.scan for f, on in zip(changed[span], active[span]) if on], [250])
        self.assertEqual(actual, {
            "One zero": (0, 0, 0, 0, 0, 0),
            "Two zeros": (0, 1, 0, 0, 0, 0),
            "Overshoot": (0, 1, 0, 1, 0, 0),
            "Larger overshoot": (0, 1, 1, 1, 0, 0),
            "Late zero": (0, 0, 0, 0, 0, 0),
            "Partial pair, 0 extra": (0, 111, 111, 0, 1, 0),
            "Partial pair, 1 extra": (0, 111, 111, 0, 111, 0),
            "Partial pair, 2 extra": (0, 111, 111, 0, 111, 111),
        })

    def test_small_change_delays_fourth_rule(self):
        start, frames = self.miss
        i = next(i for i, f in enumerate(frames) if f.scan == 140)
        value = frames[i].samples[start.channels.index(56)]
        for reduction, expected in ((5, 501), (6, 106)):
            changed = frames.copy()
            changed[i] = inject(start, frames[i], {56: value - reduction})
            results = replay(start, changed)
            self.assertEqual(results["Fourth"].peaks[i:i + 2], (expected, 525))
            self.assertEqual(results["Third"].peaks[i], 501)
