"""Experiment 136. Verify the fresh Lite measurements and cross-replays."""

import unittest

from lab import close_holds, live_pairs
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.local_noise import samples
from lab.peaks import screen


class CloseHoldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = close_holds.rounds()

    def test_idle_and_placement(self):
        idle = list(starts("close-idle-a4lite"))
        self.assertEqual([len(fs) for _, fs in idle], [32, 1025] * 2)
        self.assertFalse(any(f.point or f.snapshot[-1] for _, fs in idle for f in fs))
        self.assertEqual(len(self.runs), 4)
        self.assertEqual(min(f.polls for _, fs in self.runs for f in fs), 16212)
        for (spacing, first), (start, frames) in zip(live_pairs.CLOSE_ROUNDS, self.runs, strict=True):
            self.assertEqual(len(frames), 1025)
            self.assertTrue(start.rule.paused)
            self.assertFalse(any(f.home for f in frames))
            for bank in start.offsets:
                (x, y), = screen(bank)[1]
                self.assertLess(abs(x - 320), 64)
                self.assertLess(abs(y - 448), 64)
            cues = live_pairs.close_actions(spacing, first)
            self.assertEqual(cues[live_pairs.RETURN], "Hold " + spacing)
            self.assertEqual(cues[704], "Lift " + first)
            tap = [screen(reference_values(start, f))[1] for f in frames[64:224]]
            self.assertTrue(any(len(p) == 2 and max(y for _, y in p) >= 768 for p in tap))

    def test_returns_and_lift_order(self):
        expected = [(164, 582, 35.5, 260, 156), (364, 447, 3.0, 296, 157),
                    (363, 577, 4.0, 297, 158), (162, 525, 27.9, 296, 180)]
        for (_, first), (start, frames), result in zip(live_pairs.CLOSE_ROUNDS, self.runs,
                                                       expected, strict=True):
            (gap, weak), bias, scores = close_holds.compare(start, frames)
            self.assertEqual((gap, weak, bias), result[:3])
            for counts in scores.values():
                self.assertEqual(counts, {"joins": 1, "immediate": 1, "reference": result[3],
                                          "pairs": result[3], "single": result[4]})
            live = live_pairs.verify(frames)
            self.assertEqual(live_pairs.compare(start, frames, live)["raw_pairs"], result[3])
            points = [p.report[0] for p in live[live_pairs.RETURN:]]
            last = max(i for i, p in enumerate(points) if len(p) == 2)
            left, right = sorted(points[last], key=lambda item: item[1][0])
            keep = left if first == "right" else right
            self.assertEqual({label for p in points[last + 1:] for label, _ in p}, {keep[0]})

    def test_transfer(self):
        self.assertEqual([c["pairs"] for c in close_holds.crossed(self.runs)], [260, 296, 297, 296])
        self.assertEqual(close_holds.measure(r[-1] for r in samples("local-touch")), (192, 277))
        cases = list(close_holds.earlier(self.runs))
        self.assertEqual([c["pairs"] for _, _, c, _, _ in cases], [159, 158, 151, 151, 117, 121, 156, 157])
        self.assertEqual([reported for *_, reported, _ in cases], [0, 0, 4, 3, 0, 0, 0, 0])
        self.assertEqual([corrected for *_, corrected in cases], [118, 118, 117, 116, 118, 118, 118, 118])
