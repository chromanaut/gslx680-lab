import unittest

from lab.baseline import starts_from_log
from lab.gentle_retaps import compare
from lab.grid_onsets import matched
from lab.grid_recovery import verify
from lab.paths import EXAMPLES


class GentleRetapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lite = list(compare(EXAMPLES / "grid-onsets-a4lite.log.gz"))

    def test_lite_idle(self):
        segments = list(starts_from_log(EXAMPLES / "grid-onsets-idle-a4lite.log.gz", expected="grid-idle"))
        self.assertEqual([len(fs) for _, fs in segments], [32, 1025] * 2)
        for start, frames in segments:
            current, distant = verify(start, frames)
            self.assertEqual(current, distant)
            self.assertFalse(any(current.screen) or any(current.home))

    def test_marked_positive_control(self):
        marked = list(compare(EXAMPLES / "grid-onsets-a4.log.gz"))
        self.assertEqual([i for i, r in enumerate(marked, 1) if r.retries], [6])
        self.assertEqual(marked[5].proposals, (605, 606, 607, 608))
        self.assertEqual(marked[5].retries, (606,))
        self.assertEqual(marked[5].gains, (606, 607, 608))
        self.assertFalse(any(r.losses for r in marked))

    def test_assigned_lite_pairs_and_bottom_taps(self):
        trials = [r.trial for r in self.lite]
        self.assertFalse(any(t.issue for t in trials))
        self.assertEqual([t.reports for t in trials], [0, 7, 7, 0, 0, 6, 7, 0])
        self.assertTrue(all(matched(trials[i], trials[i + 1]) for i in (0, 2, 4)))
        self.assertEqual([len(t.levels) for t in trials], [6, 6, 6, 7, 6, 7, 0, 0])

    def test_guard_accepts_every_proposal_without_a_partial_retry(self):
        self.assertEqual([r.proposals for r in self.lite],
                         [(), tuple(range(610, 616)), (602, 603), (), (), tuple(range(604, 608)), (), ()])
        self.assertFalse(any(r.retries or r.gains or r.losses for r in self.lite))
        for row, count in zip(self.lite, (5, 0, 3, 6, 6, 2, 0, 0), strict=True):
            five, guard, two = row.trial.scores
            self.assertEqual(five.scans, count)
            self.assertEqual(guard.scans, count + len(row.proposals))
            self.assertEqual(guard, two)
            self.assertFalse(any(s.split or s.early or s.late for s in row.trial.scores))
        self.assertTrue(self.lite[1].trial.scores[0].missed)
        self.assertTrue(self.lite[1].trial.scores[1].full)
