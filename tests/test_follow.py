import unittest
from types import SimpleNamespace

from lab import baseline, held
from lab.paths import EXAMPLES


def header(first, *, index=0, change=None):
    # Distinct banks and channels catch index-based instead of channel-based matching.
    channels = (*range(first, first + 40), 140)
    words = [8 * (1000 + 200 * bank + c + (change == (bank, c)))
             for bank in range(2) for c in channels]
    return f"n {index}" + "".join(f" {word:08x}" for word in words)


class FollowTests(unittest.TestCase):
    def test_median_and_screen_limits(self):
        start = SimpleNamespace(frame=lambda y: SimpleNamespace(
            home=False, point=(320, y) if y else None))
        for y, first in ((32, 100), (224, 80), (448, 50), (672, 10), (864, 0)):
            seq = iter([320] * 15 + [None, 864] + [y] * 15)
            self.assertEqual(held.select_band(start, lambda _: next(seq)), first)
            self.assertIsNone(next(seq, None))

    def test_noncentral_reference(self):
        clear = held.Start(header(50), tag="n")
        replies = iter(["r 80 " + header(80), "f 80 " + header(80, index=1, change=(1, 112))])
        commands = []

        def read(op):
            commands.append(op)
            return next(replies)

        start = held.follow_start(clear, 80, read)
        self.assertEqual(commands, ["\x0bI", "\x0c"])
        self.assertEqual(start.channels, (*range(80, 120), 140))
        self.assertEqual(start.offsets[1][32], 1)
        self.assertEqual(sum(map(sum, start.offsets)), 1)
        self.assertEqual(start.index, 1)

    def test_reject_wrong_reference(self):
        clear = held.Start(header(50), tag="n")
        for line in ("r 40 " + header(40), "r 80 " + header(80, index=1),
                     "r 80 " + header(80, change=(1, 83)), "r 80 " + header(80, change=(0, 140))):
            with self.assertRaises(ValueError):
                held.follow_start(clear, 80, lambda _: line)
        with self.assertRaises(ValueError):
            held.selected_start("f 110 " + header(110), "f", 110)
        with self.assertRaises(ValueError):
            held.selected_start("f 90 " + header(90), "f", 80)

    def test_all_bands(self):
        name = "follow-idle-a4"
        result = held.replay(EXAMPLES / f"{name}.log.gz", lambda _: None)
        self.assertEqual(result, "follow idle  11/11 clear bands")
        starts = list(baseline.starts(name))
        self.assertEqual([s.channels[0] for s, _ in starts[1::2]], list(range(0, 101, 10)))
        self.assertEqual(sum(len(fs) for _, fs in starts), 1408)

    def test_gestures_and_boundary_word(self):
        messages = []
        result = held.replay(EXAMPLES / "follow-touch-a4.log.gz", messages.append)
        self.assertEqual(result, "follow touch  6/6 clean retaps, 5/6 complete holds")
        self.assertEqual(sum("sole corrected scans" in m for m in messages), 6)
        self.assertTrue(any("scan 320, screen 247, strongest neighbor 30" in m for m in messages))
        trials = list(baseline.starts("follow-touch-a4"))[1::2]
        self.assertEqual([s.channels[0] for s, _ in trials], [40, 80, 20, 40, 70, 20])
        # Channel 57 spans the page's final word on even scans in band 40.
        # A quiet interval after the tap must be clear on both parities.
        start, frames = trials[3]
        self.assertEqual(start.channels[17], 57)
        quiet = [f for f in frames if 142 <= f.scan < 166]
        self.assertEqual(len(quiet), 24)
        self.assertTrue(all(f.samples[17] < -100 and not f.down for f in quiet))
        _, frames = trials[4]
        last = next(f for f in frames if f.scan == 466)
        self.assertEqual((last.peak, last.screen_peak), (195, 166))
