import unittest
from collections import defaultdict

from lab.centered_retaps import Sample, interval
from lab.combined_recovery import RULES, Score, grids, history, measure, pairs, replay, score, stress, totals
from lab.guarded_retaps import grid_recordings
from lab.partial_rise import paired_frames
from lab.pause_recovery import held, with_edge
from lab.retap_home import Trial
from lab.retap_rise_only import proposals_with_home
from lab.retap_rises import evidence


def summary(rows):
    return dict(zip(RULES, totals(rows), strict=True))


class CombinedRecoveryTests(unittest.TestCase):
    def test_split_and_short_runs_are_distinct(self):
        self.assertEqual(score((True, False, True, False, True), 2, 5, 1),
                         Score(0, 0, 1, 0, 2, 0, 0, 0))
        self.assertEqual(score((True, False, True, True, True), 1, 4),
                         Score(0, 1, 0, 0, 2, 1, 1, 0))

    def test_history_and_following_holds(self):
        groups = history()
        taps = summary(groups["History"])
        self.assertEqual(taps["Five"], Score(7, 7, 0, 77, 1771, 21, 0, 83))
        self.assertEqual(taps["Level"], Score(5, 6, 0, 80, 1779, 21, 0, 85))
        holds = summary(groups["Following holds"])
        self.assertEqual(holds["Level"], Score(0, 1, 1, 57, 934, 0, 0, 58))
        self.assertEqual(holds["Settle"], Score(0, 0, 0, 59, 944, 0, 0, 59))
        self.assertEqual(set(totals(groups["Lite 113"])), {Score(0, 0, 0, 10, 58, 0, 0, 10)})
        self.assertEqual(set(totals(groups["Lite holds"])), {Score(0, 2, 0, 8, 158, 0, 0, 10)})

    def test_pairs_and_grid_history(self):
        for device, expected in (("a4", (1, 3, 2)), ("a4lite", (2, 3, 3))):
            rows = summary(scores for bottom, scores in pairs(device) if bottom)
            self.assertEqual(tuple(rows[k].clean for k in RULES[:3]), expected)
        groups = defaultdict(list)
        for label, row in grids():
            groups[label].append(row)
        self.assertEqual(summary(groups["Grid"])["Guard"], Score(0, 2, 0, 10, 68, 0, 0, 12))
        self.assertEqual(summary(groups["Short"])["Rise"].scans, 51)
        self.assertEqual(summary(groups["Isolated"])["Rise"].scans, 65)

    def test_marked_second_trial_starts_below_threshold(self):
        start, frames = held("second-contact-a4")[1]
        gap, begin, _ = interval(frames)
        peaks = {f.scan: f.screen_peak for f in frames[:begin - gap] if f.point is not None}
        data = with_edge(start, frames, peaks)
        stream = proposals_with_home((0,) + start.channels, data, pause_home=True)
        first, extra = next((i, extra) for i, (_, extra, _) in enumerate(stream) if extra)
        self.assertEqual((first, data[first].scan), (begin + 1, 489))
        for offset, expected in ((0, (42, [28, 27, 14])), (-1, (299, [192, 124, 76]))):
            rise, near = evidence(*extra[:2], data[begin + offset].samples[:-1])
            self.assertEqual((rise, near[:3]), expected)

    def test_temporary_reports_stop_at_original_deadline(self):
        start, frames = held("centered-retaps-a4")[7]
        _, begin, end = interval(frames)
        for remaining in (0, 1, 4):
            padding = [None] * (1024 - begin - remaining)
            data = [Sample(i + 17, f.samples if f else (0,) * len(start.channels))
                    for i, f in enumerate(padding + frames[:end])]
            self.assertEqual([sum(row) for row in replay(start, data)], [0] * 5 + [remaining] * 3)

    def test_paired_home_disturbances_do_not_count_as_clean(self):
        t = next(Trial(*args) for args in grid_recordings() if args[:2] == (94, 3))
        frames = paired_frames(t, (52, 57, 62, 67), 2, home=True)
        rows = measure(replay(t.start, frames), *t.tap, t.lift)
        self.assertEqual(rows[2:], (Score(0, 0, 0, 1, 5, 1, 1, 0),) * 6)

    def test_synthetic_false_reports(self):
        self.assertEqual(dict(stress()), {
            "After retap": (0,) * 7 + (111,),
            "Immediate +64": (0,) * 6 + (4, 0),
            "Immediate +143": (0,) * 6 + (4, 0),
            "Immediate +195": (0,) * 5 + (4, 4, 4),
            "Zero, Home False": (0, 3) + (0,) * 6,
            "Zero, Home True": (0,) * 8,
        })
