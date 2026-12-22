import unittest

from lab.below_threshold import ramps, replay
from lab.centered_retaps import Sample, interval
from lab.combined_recovery import pairs, totals
from lab.pause_recovery import held, with_edge
from lab.retap_coverage import Band


def marked_trial():
    start, frames = held("second-contact-a4")[1]
    gap, begin, end = interval(frames)
    peaks = {f.scan: f.screen_peak for f in frames[:begin - gap] if f.point is not None}
    band = Band((0,) + start.channels, start.width + 1)
    return band, with_edge(start, frames, peaks), begin, end


class BelowThresholdTests(unittest.TestCase):
    def test_only_above_threshold_part_of_marked_tap_returns(self):
        start, frames, begin, end = marked_trial()
        five, guard, *variants = replay(start, frames)
        self.assertEqual(five, guard)
        self.assertFalse(any(guard[begin:]))
        for screen in variants:
            self.assertEqual([f.scan for f, a, b in zip(frames, screen, guard, strict=True) if a != b],
                             [489, 490, 491, 492])
            self.assertEqual(screen[begin:end], (False, True, True, True, True, False))

    def test_second_neighbor_margin_on_the_marked_tap(self):
        start, frames, begin, end = marked_trial()
        first = begin + 1
        for loss, expected in ((3, 4), (4, 0)):
            changed = frames.copy()
            samples = list(frames[first].samples)
            samples[start.channels.index(52)] -= loss
            changed[first] = Sample(frames[first].scan, tuple(samples))
            continuing, two = replay(start, changed)[-2:]
            self.assertEqual(sum(continuing[begin:end]), 4)
            self.assertEqual(sum(two[begin:end]), expected)

    def test_previous_scan_must_be_consecutive(self):
        start, frames, begin, end = marked_trial()
        for drop in (begin - 1, begin):
            results = replay(start, frames[:drop] + frames[drop + 1:end])
            # With 488 missing, Guard itself sees the entire rise from 487.
            # A gap must disable only the new fallback.
            self.assertEqual(results[2:], (results[1],) * 4)
            self.assertEqual(sum(results[1][-5:]), 4 if drop == begin else 0)

    def test_fallback_cannot_extend_the_deadline(self):
        start, frames, begin, end = marked_trial()
        for remaining in (0, 1, 4):
            padding = [None] * (1024 - begin - 1 - remaining)
            data = [Sample(i + 17, f.samples if f else (0,) * len(start.channels))
                    for i, f in enumerate(padding + frames[:end])]
            counts = [sum(row[-6:]) for row in replay(start, data)]
            self.assertEqual(counts, [0, 0] + [remaining] * 4)

    def test_after_bottom_contact(self):
        for device, expected in (("a4", [1, 2, 3, 3, 3, 3]), ("a4lite", [2, 3, 3, 3, 3, 3])):
            rows = [scores for bottom, scores in pairs(device, model=replay) if bottom]
            self.assertEqual([s.clean for s in totals(rows)], expected)

    def test_injected_rises_with_and_without_home(self):
        actual = list(ramps())
        for home in (False, True):
            self.assertEqual([row[1:] for row in actual if row[0] == home], [
                (1, 0, 0, (0, 0, 0, 0, 0, 0)),
                (1, 0, 64, (0, 0, 3, 0, 0, 0)),
                (1, 32, 32, (0, 0, 3, 3, 0, 0)),
                (1, 64, 64, (0, 0, 3, 3, 0, 0)),
                (1, 32, 64, (0, 0, 3, 3, 3, 0)),
                (2, 32, 64, (0, 0, 3, 3, 3, 3)),
            ])
