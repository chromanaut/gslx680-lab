import unittest

from lab.distant_neighbor import boundaries, marked, replay, taps
from lab.guarded_retaps import grid_recordings, pulse_trials
from lab.home_neighbor import CASES
from lab.partial_rise import CELLS, paired
from lab.retap_home import Trial
from lab.retap_neighbor_rise import independent_rise
from lab.retap_reference import Reference
from lab.retap_rise_only import proposals_with_home
from lab.retap_rises import totals


class DistantNeighborTests(unittest.TestCase):
    def test_no_retap_and_marked_tap_boundary(self):
        self.assertEqual(list(boundaries()), [
            (14, (4, 4), [(3, 3)] * 2),
            (15, (4, 4), [(0, 0)] * 2),
            (16, (2, 2), [(0, 0)] * 2),
            (24, (0, 0), [(0, 0)] * 2)])

    def test_only_marked_bottom_pulse_changes_detection(self):
        self.assertEqual(totals(taps(marked())), [(12, 44)] * 6)
        self.assertEqual(totals(taps(pulse_trials())), [(12, 44)] * 2 + [(11, 40)] * 2 + [(12, 44)] * 2)

    def test_distant_limit_cannot_relax_nearby_or_home_checks(self):
        channels, frames, tap = list(pulse_trials())[4]
        previous = Reference(True)
        stream = proposals_with_home(channels, frames, pause_home=True)
        rises = []
        for i, (f, (screen, extra, paused)) in enumerate(zip(frames, stream, strict=True)):
            if tap[0] <= i < tap[1]:
                raw, shifts, local = extra
                self.assertFalse(screen or local or paused)
                rises.append((f.scan, independent_rise(raw, shifts, previous.anchor)))
                for nearby, home in ((False, False), (True, False), (False, True)):
                    rule = Reference(True, previous.anchor, distant_limit=15)
                    active = rule.step(f.samples[:-1], False, (raw, shifts, nearby), require_neighbor=home)
                    self.assertEqual(active, not (nearby or home))
            previous.step(f.samples[:-1], screen, extra, require_neighbor=paused)
        self.assertEqual(rises, [(138, 17), (139, 21), (140, 15), (141, 22)])

    def test_paired_disturbances_and_ordinary_bypass(self):
        trials = {args[:2]: Trial(*args) for args in grid_recordings() if args[:2] in CASES}
        for key, n in (((90, 6), 3), ((94, 3), 5)):
            early, counts, late = paired(trials[key], CELLS, 3, home=False, model=replay)
            self.assertEqual(early, (3, 3, 0, 0, 0, 0))
            self.assertEqual(counts, (n, n, 0, 0, 0, 0))
            self.assertEqual(len(late), 3)
            self.assertTrue(all(row == (True, True, False, False, False, False) for _, row in late))
        early, counts, late = paired(trials[96, 6], CELLS, 3, home=False, model=replay)
        self.assertEqual(early, (3,) * 6)
        self.assertEqual(counts, (5,) * 6)
        self.assertEqual(len(late), 3)
        self.assertTrue(all(all(row) for _, row in late))
        early, counts, late = paired(trials[94, 3], CELLS, 2, home=True, model=replay)
        self.assertEqual((early, counts, late), ((1,) * 6, (5,) * 6, ((596, (True,) * 6),)))
