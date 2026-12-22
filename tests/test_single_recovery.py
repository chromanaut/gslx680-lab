import unittest

from lab.centered_retaps import Sample
from lab.distant_probe import cases, grid
from lab.guard_paths import gentle, point
from lab.guarded_retaps import ScreenPause
from lab.recovery import CLOSED
from lab.retap_coverage import Band
from lab.single_recovery import Audit, Single


CHANNELS = tuple(range(141))
BAND = Band(CHANNELS, 140)


def run(rows, first=17):
    rule = Single(CHANNELS, 16)
    reports = [rule.report(scan, row) for scan, row in enumerate(rows, first)]
    return rule, reports


class SingleRecoveryTests(unittest.TestCase):
    def test_fixed_grids_match_state_and_publication(self):
        audit = Audit()
        for name, rows in cases():
            with self.subTest(case=name):
                old = ScreenPause(CHANNELS, 16, pause_home=True)
                single = Single(CHANNELS, 16)
                frames = [Sample(i, row) for i, row in enumerate(rows, 17)]
                audit.compare(BAND, frames)
                for f in frames:
                    old.step(f.scan, f.samples)
                    single.report(f.scan, f.samples)
                    self.assertEqual(single.state, old.state)
                    self.assertEqual(single.shift, old.shift)
                    self.assertEqual(single.paused, bool(old.blocked))
        self.assertEqual(audit.scans, 112)

    def test_prior_contact_preserves_raw_coordinates_and_home(self):
        drop = grid(62, 67, 140)
        touch = grid(contact=(0, 140))
        clean, before = run([drop] * 5 + [touch])
        paused, after = run([touch] + [drop] * 5 + [touch])
        self.assertFalse(clean.paused)
        self.assertTrue(paused.paused)
        self.assertEqual((clean.shift[140], paused.shift[140]), (320, 0))
        self.assertTrue(before[-1].home and after[-1].home)
        self.assertEqual(after[-1].position, point(touch[:140]))
        self.assertNotEqual(before[-1].position, after[-1].position)
        self.assertTrue(after[-1].ordinary)
        audit = Audit()
        rows = [touch] + [drop] * 5 + [touch]
        audit.compare(BAND, [Sample(i, row) for i, row in enumerate(rows, 17)])
        self.assertEqual(audit.moved_if_corrected, 1)

    def test_home_only_and_restart(self):
        home = grid(contact=(140,))
        drop = grid(62, 67, 140)
        rule, reports = run([drop] * 4 + [home] + [drop] * 5)
        self.assertTrue(reports[4].home)
        self.assertFalse(reports[4].screen)
        self.assertEqual(rule.state, 26)
        self.assertEqual(rule.shift[140], 0)
        self.assertFalse(rule.report(27, grid()).home)
        ordinary, _ = run([grid(140)] * 5)
        self.assertTrue(ordinary.report(22, grid()).home)

    def test_home_cannot_hide_initial_or_late_overflow(self):
        contact = grid(contact=(0,))
        wide = grid(*range(12), 140)
        closed, _ = run([contact] + [wide] * 5)
        self.assertEqual(closed.state, CLOSED)
        self.assertFalse(any(closed.shift))
        initial, _ = run([contact, grid(0, 1)] + [wide] * 5)
        self.assertEqual(initial.state, 22)
        self.assertEqual(initial.shift[:2], [320, 320])
        self.assertFalse(any(initial.shift[2:]))

    def test_rejected_proposal_still_blocks_follow_up(self):
        drop = grid(62, 67, 72)
        prefix = [grid(contact=(0,)), grid(62, 67)] + [drop] * 4
        quiet, _ = run(prefix + [drop])
        rejected, reports = run(prefix + [grid(72), drop])
        self.assertEqual(quiet.shift[72], 320)
        self.assertFalse(reports[-2].screen)
        self.assertEqual(rejected.shift[72], 0)

    def test_pause_does_not_extend_deadline(self):
        rows = [grid(contact=(0,)), grid(62, 67)] + [grid(62, 67, 72)] * 5
        on_time, _ = run(rows, first=1035)
        self.assertEqual(on_time.state, 1040)
        self.assertEqual(on_time.shift[72], 0)
        late, _ = run(rows, first=1036)
        self.assertEqual(late.state, CLOSED)
        self.assertFalse(any(late.shift))

    def test_marked_retaps_keep_partial_retry_disabled(self):
        rows = gentle("a4", model=Audit().compare)
        self.assertEqual([r.scores[-1].scans for r in rows], [0, 3, 0, 2, 5, 0, 0, 0])

    def test_lite_gentle_retaps(self):
        audit = Audit()
        rows = gentle("a4lite", model=audit.compare)
        self.assertEqual([r.scores[-1].scans for r in rows], [5, 6, 5, 6, 6, 6, 0, 0])
        self.assertEqual(audit.added, 12)
        self.assertEqual(audit.positions, audit.ordinary + audit.added)
