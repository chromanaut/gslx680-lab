import unittest

from lab.distant_recovery import edge_runs
from lab.pause_recovery import held
from lab.peaks import NEIGHBORS
from lab.recovery_rebounds import groups, lifts, lite, marked, support, totals
from lab.retap_confirm import inject


class RecoveryReboundTests(unittest.TestCase):
    def test_lite_contacts_and_clear_intervals(self):
        trials = dict(lite())
        self.assertEqual({n: r.active for n, r in trials.items()}, {
            2: (4, 4, 4, 4), 3: (0, 3, 3, 2), 6: (0, 5, 5, 5), 7: (4, 4, 4, 4)})
        self.assertEqual([(r.quiet, r.quiet_peak, r.margin, r.max_step) for r in trials.values()],
                         [(162, 63, 210, 39), (160, 32, 172, 32),
                          (152, 35, 184, 71), (157, 35, 233, 30)])
        self.assertEqual(list(totals(trials.values())),
                         [(1893, 0, 0), (2859, 2859, 0), (1597, 1597, 1597)])

    def test_marked_lift_controls(self):
        rows = dict(lifts())
        self.assertEqual(list(rows), [5, 6, 7, 8])
        self.assertEqual(sum(r.quiet for r in rows.values()), 797)
        self.assertEqual(max(r.quiet_peak for r in rows.values()), 52)
        self.assertEqual(min(r.margin for r in rows.values()), 219)
        self.assertEqual(max(r.max_step for r in rows.values()), 39)
        self.assertEqual(list(totals(rows.values())),
                         [(2191, 0, 0), (3591, 3591, 0), (1997, 1997, 1997)])

    def test_short_taps_with_simulated_edge(self):
        rows = [r.active for _, _, r in marked()]
        self.assertEqual(len(rows), 14)
        self.assertEqual([(sum(v > 0 for v in group), sum(group)) for group in zip(*rows, strict=True)],
                         [(5, 12), (12, 44), (12, 43), (11, 37)])
        self.assertEqual(rows[1], (0, 4, 4, 0))
        self.assertEqual(rows[8], (0, 4, 3, 2))

    def test_physical_neighbors_and_unique_groups(self):
        # 62 and 67 are adjacent. 62 and 63 have a column between them.
        shifts = {62: 180, 67: 200, 63: 120}
        self.assertEqual(list(groups(shifts, 1)), [(62,), (67,)])
        self.assertEqual(list(groups(shifts, 2)), [(62, 67), (67, 63)])
        self.assertEqual(list(groups(shifts, 3)), [(62, 67, 63)])
        levels = dict.fromkeys(NEIGHBORS[62], 100)
        self.assertEqual(support(levels | {62: 179}), -1)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            support({62: 180, 67: 65})

    def test_partial_rebound_on_lite_trial_six(self):
        start, frames = held("second-contact-a4lite")[5]
        edges = {f.scan: f.screen_peak for f in frames if f.point}
        i = 387 - frames[0].scan
        # All three raw differences remain negative. Move each neighbor
        # through the first nonzero centroid weight, one count at a time.
        for a, b, expected in ((64, 64, 0), (65, 64, 1), (64, 65, 1), (65, 65, 2)):
            changed = frames.copy()
            changed[i] = inject(start, frames[i], {62: -381, 52: a - 371, 67: b - 221})
            current, _, restored = edge_runs(start, changed, edges)
            self.assertEqual((current.peaks[i], restored.peaks[i]), (3, 180))
            levels = {c: v + shift for c, v, shift in zip(start.channels[:-1],
                      changed[i].samples[:-1], restored.shifts[1:-1], strict=True)}
            self.assertEqual(support(levels), expected)
