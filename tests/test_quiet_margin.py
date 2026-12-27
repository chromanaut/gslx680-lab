"""Experiment 177. Keep publication, reference labels and idle transfers separate."""

import unittest
from types import SimpleNamespace

from lab import confirmed_retry, quiet_margin
from lab.baseline import starts


class QuietMarginTests(unittest.TestCase):
    def test_distance_from_contact_includes_home_and_both_sides(self):
        frames = [SimpleNamespace(peak=0, bezel=0) for _ in range(67)]
        frames[33].bezel = 180
        groups = list(quiet_margin.groups(frames))
        self.assertEqual(groups, (["quiet"] + ["near"] * 24 + ["boundary"] * 8 + ["contact"]
                                  + ["final"] * 8 + ["near"] * 24 + ["quiet"]))

    def test_provisional_grid_cannot_publish_immediately(self):
        rows = dict(confirmed_retry.timing_cases())["confirm"]
        model = confirmed_retry.Confirmed()
        model.report(17, rows[0])  # Home interrupts startup.
        readings = [quiet_margin.observe(model, scan, row) for scan, row in enumerate(rows[1:], 18)]
        pending, hit = readings[24:26]
        self.assertTrue(pending.provisional)
        self.assertFalse(pending.reported)
        self.assertGreater(pending.gap, 0)
        self.assertEqual((hit.reported, hit.gap), (True, 0))

    def test_bank_alignment_and_contiguity(self):
        source = SimpleNamespace(index=0, offsets=((10,) * 141, (20,) * 141))
        held = SimpleNamespace(index=1, offsets=((2,) * 141, (5,) * 141))
        frames = [SimpleNamespace(scan=i + 17, samples=(i,) * 141, peak=0, bezel=0)
                  for i in range(quiet_margin.LENGTH + 1)]
        # Scan 17 in the held capture needs the second bank, so skip source scan 17.
        rows = list(quiet_margin.background(held, 17, source, frames))
        self.assertEqual([row[0] for row in rows[:3]], [16, 10, 18])
        rows = list(quiet_margin.background(held, 18, source, frames))
        self.assertEqual([row[0] for row in rows[:3]], [8, 16, 10])
        frames[2].scan += 2
        with self.assertRaises(ValueError):
            list(quiet_margin.background(held, 18, source, frames))

    def test_marked_a4_slow_lift(self):
        start, frames = list(starts("margin-lifts-a4"))[1]
        model = confirmed_retry.Confirmed()
        readings = {f.scan: quiet_margin.observe(model, f.scan, f.samples) for f in frames}
        self.assertEqual([s for s in range(909, 1042) if readings[s].reported], [909, 910])
        self.assertEqual(readings[911].gap, 4)
        self.assertEqual((readings[917].peak, readings[917].independent, readings[917].gap), (203, 7, 61))
        scan, saved = quiet_margin.settled(frames)
        self.assertTrue(saved.paused)
        self.assertGreater(scan, saved.state + quiet_margin.GUARD)
        idle, source = list(starts("margin-idle-a4"))[1]
        rows = quiet_margin.background(start, scan, idle, source)
        self.assertFalse(any(quiet_margin.observe(saved, i, row).reported for i, row in enumerate(rows, scan)))

    def test_lite_split_hold(self):
        _, frames = list(starts("retry-lifts-a4lite"))[1]
        model = confirmed_retry.Confirmed()
        stats = quiet_margin.Stats()
        previous = False
        for i, frame in enumerate(frames):
            reading = quiet_margin.observe(model, frame.scan, frame.samples)
            if i >= 384 and frame.down and not reading.reported:
                stats.add(reading, previous)
            previous = reading.reported
        self.assertEqual((stats.counts["scans"], stats.counts["crossings"], stats.min_gap), (21, 12, 2))
