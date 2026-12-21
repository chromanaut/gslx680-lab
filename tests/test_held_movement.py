import unittest

from lab import held
from lab.baseline import starts_from_log
from lab.distant_recovery import Distant
from lab.held_movement import previous, trials
from lab.pause_recovery import project
from lab.paths import EXAMPLES
from lab.recovery import CLOSED


LOG = EXAMPLES / "distant-movement-a4lite.log.gz"


class HeldMovementTests(unittest.TestCase):
    def test_schedule(self):
        cues = []
        held.replay(LOG, cue=cues.append)
        actions = ["Stay still", "Press a little firmer", "Slide down two millimeters"]
        expected = []
        for n, action in enumerate(actions + actions[::-1], 1):
            expected.extend([f"{n}/6 Hold center", action, "Lift", "Tap center"])
        self.assertEqual([cue for cue in cues if "minimum wait" not in cue], expected)

    def test_idle(self):
        idle = EXAMPLES / "distant-movement-idle-a4lite.log.gz"
        segments = list(starts_from_log(idle, expected="distant-idle"))
        self.assertEqual([len(fs) for _, fs in segments], [32, 1025] * 2)
        for start, frames in segments:
            self.assertFalse(any(f.point or f.home for f in frames))
            self.assertFalse(any(start.rule.shift))

    def test_previous_bottom_and_center_reports(self):
        rows = list(previous())
        bottom = [(hits, total) for _, _, label, hits, total in rows if label == "bottom"]
        self.assertEqual(sum(n for _, n in bottom), 73)
        self.assertFalse(any(hits for hits, _ in bottom))
        self.assertEqual([(exp, n, hits, total) for exp, n, label, hits, total in rows if label == "other"],
                         [(90, 1, 0, 1), (94, 1, 294, 310), (94, 6, 0, 5)])

    def test_clarified_repeat(self):
        rows = list(trials(LOG))
        self.assertEqual([len(r.held) for r in rows], [0, 163, 68, 79, 191, 0])
        self.assertEqual([r.decision for r in rows], [395, CLOSED, CLOSED, CLOSED, CLOSED, 393])
        self.assertEqual([r.tap for r in rows], [6, 5, 5, 6, 7, 6])
        self.assertEqual([r.detected for r in rows], [6, 0, 3, 3, 7, 5])
        self.assertEqual([r.pause for r in rows], [6, 5, 5, 6, 7, 5])
        self.assertFalse(any(r.dips or r.outside or r.home for r in rows))
        self.assertEqual([round(r.late_dy, 2) for r in rows], [0, .28, .23, .35, .30, 0])
        self.assertEqual([round(r.late_ratio, 2) for r in rows], [1.06, 2.31, 1.09, 1.08, 2.07, 1.08])

    def test_firmer_hold_excludes_the_recovery_sites(self):
        start, frames = list(starts_from_log(LOG))[3]  # round 2, after the placement
        rule = Distant(start.channels, frames[0].scan - 1)
        for f in frames:
            if f.scan == 401:  # first clear center scan
                break
            rule.step(f.scan, f.samples)
        pause = project(frames, start.width)
        self.assertEqual(pause.state, 405)
        sites = {c for c, amount in enumerate(pause.shifts) if amount}
        self.assertEqual(sites, {52, 62, 67})
        self.assertTrue(sites <= rule.blocked)
        self.assertFalse(any(start.rule.shift))
        self.assertEqual([f.screen_peak for f in frames if 618 <= f.scan <= 622], [66, 125, 168, 168, 70])
