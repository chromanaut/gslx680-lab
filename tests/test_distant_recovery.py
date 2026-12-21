import unittest

from lab.centered_retaps import Sample
from lab.distant_recovery import distant, drops, lifts, ordinary_contacts, original, rebound, retaps
from lab.pause_recovery import held
from lab.recovery import CLOSED
from lab.retap_continuation import cases


def simulate(channels, rows):
    return distant(channels, [Sample(i, row) for i, row in enumerate(rows, 17)])


class DistantTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.centered = held("centered-retaps-a4")
        cls.taps = held("follow-touch-a4") + cls.centered
        cls.controls = held("lift-control-a4") + held("lift-control-repeat-a4")

    def test_tap_timing(self):
        for before, taps, scans in ((None, 12, 44), (7, 12, 44), (6, 10, 36), (5, 5, 12),
                                    (4, 6, 16), (3, 9, 27), (2, 10, 35), (1, 11, 38)):
            current, pause, guarded = zip(*retaps(self.taps, before), strict=True)
            self.assertEqual(len(guarded), 14)
            self.assertEqual(guarded, pause)
            self.assertEqual((sum(n > 0 for n in guarded), sum(guarded)), (taps, scans))
            if before is None:
                self.assertEqual((sum(n > 0 for n in current), sum(current)), (5, 12))

    def test_recorded_sequences_and_remote_rebounds(self):
        self.assertEqual(ordinary_contacts(self.taps + self.controls), 30)
        results = list(lifts(self.controls))
        self.assertEqual([row[:-1] for row in results], [
            (5, 41, 188, 57, 411, -479, 197, 52), (6, 24, 186, 52, 446, -528, 199, 39),
            (7, 20, 184, 67, 411, -489, 201, 32), (8, 14, 185, 67, 461, -521, 200, 32)])
        for row in results:
            weak, strong = row[-1]
            self.assertLess(strong[0], 180)
            self.assertEqual(weak[1:], (179, 179, 179))
            self.assertEqual(strong[1:], (180, 180, 180))

    def test_original_starts_and_centered_rebound(self):
        recordings = list(cases())
        self.assertEqual(len(recordings), 97)
        self.assertEqual(list(original(recordings)), [
            ("six-window 8", CLOSED, 0, 0), ("short-retaps-a4 10", CLOSED, 693, 0),
            ("neighborhood-touch-a4-higher 6", CLOSED, 0, 0), ("centered 6", CLOSED, 134, 0)])
        self.assertEqual([values for _, values in rebound(*self.centered[5])],
                         [(25, 179, 25), (25, 180, 25), (25, 595, 25), (25, 595, 25)])

    def test_near_and_remote_drops(self):
        clear, screen, home = (False, False), (True, False), (False, True)
        self.assertEqual(dict(drops()), {"near": (clear, screen, clear), "Home": (clear, home, clear),
                                        "far": (clear, screen, screen)})

    def test_mask_accumulates_and_applies_to_follow_up(self):
        # 66 touches 52 and 62 diagonally/horizontally despite the interleaving.
        channels = (66, 52, 62, 2, 7, 90, 95, 140)
        first = (180, 0, 0, 0, 0, 0, 0, 0)
        second = (0, 0, 0, 0, 0, 0, 180, 0)
        low = (-300,) * len(channels)
        result = simulate(channels, [first, second] + [low] * 6)
        self.assertEqual(result.state, 23)
        self.assertEqual(result.shifts, (0, 0, 0, 236, 236, 0, 0, 0))
        both = tuple(map(max, first, second))
        self.assertEqual(simulate(channels, [both] + [low] * 6).shifts, result.shifts)

    def test_home_and_deadline(self):
        channels = (2, 52, 62, 140)
        contact, home, low = (180, 0, 0, 0), (0, 0, 0, 180), (0, -300, -300, 0)
        self.assertEqual(simulate(channels, [contact, home] + [low] * 5).state, CLOSED)
        self.assertEqual(simulate(channels, [(0, 0, 0, -300)] * 5).shifts[-1], 236)
        self.assertEqual(simulate(channels, [contact] * 1020 + [low] * 5).state, CLOSED)
        self.assertEqual(simulate(channels, [low] * 4 + [contact] + [low] * 4).state, 0)

    def test_filter_cannot_hide_overflow(self):
        channels = tuple(range(13))
        contact = (180,) + (0,) * 12
        self.assertEqual(simulate(channels, [contact] + [(-300,) * 13] * 5).state, CLOSED)
