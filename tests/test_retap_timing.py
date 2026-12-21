import unittest

from lab.baseline import starts
from lab.retap_timing import RULES, replay, stress, weakened
from lab.short_gap import MISS, SPLIT, replay as control, wide_tap
from lab.retap_confirm import disturbances


class TimingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.miss = list(starts("neighborhood-touch-a4"))[4]
        cls.split = list(starts("second-retaps-a4"))[4]

    def test_contact_duration(self):
        start, frames = self.miss
        begin, end = wide_tap(frames)
        results = replay(start, frames)
        self.assertEqual(results["Every"].peaks[begin:end], (501, 133, 136, 118))
        for key in ("Third", "Fourth", "Sustained"):
            result = results[key]
            self.assertEqual(result.peaks[begin:end], (501, 525, 517, 498))
            self.assertFalse(any(result.screen[:begin] + result.screen[end:end + 24]))
        self.assertFalse(any(results["Strong"].screen[begin:end]))
        holds = replay(*self.split)
        self.assertEqual([sum(holds[key].screen[-16:]) for key in RULES], [8, 16, 16, 16, 16])

    def test_one_weak_sample_can_cost_the_whole_tap(self):
        start, frames = self.miss
        tap = slice(*wide_tap(frames))
        results = replay(start, weakened(start, frames))
        self.assertEqual([sum(results[key].screen[tap]) for key in RULES], [1, 4, 0, 0, 4])

    def test_ordinary_reports_are_untouched(self):
        for start, frames in (self.miss, self.split, list(starts("combined-touch"))[1]):
            ordinary = control(start, frames)
            for result in replay(start, frames).values():
                self.assertEqual(result.home, ordinary.home)
                self.assertEqual(result.shifts, ordinary.shifts)
                self.assertEqual(result.state, ordinary.state)
                for before, after in zip(ordinary.peaks, result.peaks, strict=True):
                    if before >= 180:
                        self.assertEqual(after, before)

    def test_weak_ends_and_onsets(self):
        for name, n, scan, peak in (
                ("neighborhood-touch-a4-higher", 1, 479, 196),
                ("follow-touch-a4", 1, 320, 247),
                ("second-retaps-a4", 5, 257, 183),
                ("second-retaps-a4", 6, 130, 182)):
            start, frames = list(starts(name))[n]
            i = next(i for i, f in enumerate(frames) if f.scan == scan)
            self.assertEqual(replay(start, frames)["Sustained"].peaks[i], peak)

    def test_isolated_and_correlated_returns(self):
        for name, (start, frames) in ((MISS, self.miss), (SPLIT, self.split)):
            for label, changed, span in disturbances(name, start, frames):
                results = replay(start, changed)
                expected = {
                    "Partial pair, 1 extra": [1, 111, 0, 0, 111],
                    "Partial pair, 2 extra": [1, 111, 111, 0, 111],
                }
                self.assertEqual([sum(results[k].screen[span]) for k in RULES],
                                 expected.get(label, [0] * len(RULES)), label)

    def test_pulse_delay_and_simultaneous_sweep(self):
        pulse, delayed, simultaneous = stress(*self.split)
        self.assertEqual(pulse[1], [1, 111, 111, 0, 1])
        self.assertEqual(delayed[1], [0, 0, 0, 0, 0])
        self.assertEqual(simultaneous[1], [111, 111, 111, 60, 111])
