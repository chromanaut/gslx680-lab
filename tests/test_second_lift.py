from dataclasses import replace
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import held
from lab.baseline import starts_from_log
from lab.paths import EXAMPLES
from lab.recovery import CLOSED
from lab.second_lift import analyze, trials
from tests.test_second_contact import fixture as paired_fixture, frame


def fixture():
    # Keep the reported bottom contact and the two-scan return
    # from the paired recorder's synthetic data, then extend to expiry.
    yield from paired_fixture(True)
    for scan in range(361, 1042):
        yield frame(scan, state=CLOSED, clear=True)


def write_recording(path):
    lines = [line for _ in range(held.SECOND_LIFTS) for line in fixture()]
    path.write_text("follow-second-lifts\n" + "\n".join(lines) + "\nend\n")


class SecondLiftTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.directory = TemporaryDirectory()
        cls.addClassCleanup(cls.directory.cleanup)
        cls.path = Path(cls.directory.name) / "lift.log"
        write_recording(cls.path)
        cls.start, cls.frames = list(starts_from_log(cls.path))[1]

    def test_fixed_deadline_even_after_return(self):
        cues = []
        held.replay(self.path, cues.append)
        self.assertEqual(cues[1::3], ["Tap bottom"] * 6)
        self.assertEqual(cues[2::3], ["Lift"] * 6)
        self.assertEqual(self.frames[-1].scan, self.start.rule.last_scan + 1)
        row = trials(self.path)[0]
        self.assertEqual((row.lift, row.bottom, row.returns), (299, 5, 2))
        self.assertEqual((row.screen, row.projected), (0, 2))
        self.assertEqual((row.window.scans, row.window.peak, row.window.margin), (737, 416, -236))
        self.assertEqual((row.window.step, row.window.pair, row.window.local_pair), (480, 320, 320))

    def test_incomplete_final_window(self):
        path = self.path.with_suffix(".short")
        path.write_text("\n".join(self.path.read_text().splitlines()[:-2]) + "\nend\n")
        with self.assertRaises(ValueError):
            trials(path)

    def test_unexpected_reports_are_retained(self):
        frames = self.frames.copy()
        frames[-1] = replace(frames[-1], point=(320, 811), screen_peak=201, home=True)
        row = analyze(self.start, frames)
        self.assertEqual((row.screen, row.home, row.returns), (1, 1, 2))
        self.assertIn("mismatch", row.reason)
        self.assertIsNone(row.projected)
        frames[130 - 17] = replace(frames[130 - 17], point=(320, 767))
        row = analyze(self.start, frames)
        self.assertIn("misplaced", row.reason)
        self.assertEqual((row.screen, row.home), (1, 1))

    def test_missing_or_early_lift(self):
        self.assertEqual(analyze(self.start, self.frames[:280]).reason, "no lift")
        frames = self.frames.copy()
        frames[270] = replace(frames[270], peak=0)
        self.assertEqual(analyze(self.start, frames).reason, "early lift")

    def test_isolated_and_common_steps(self):
        frames = self.frames.copy()
        for scan in (335, 336):
            frames[scan - 17] = replace(frames[-1], scan=scan)
        values = list(frames[-1].samples)
        values[12] += 80
        frames[-2] = replace(frames[-2], samples=tuple(values))
        frames[-1] = replace(frames[-1], samples=tuple(v + 30 for v in values))
        window = analyze(self.start, frames).window
        self.assertEqual((window.step, window.pair, window.local_pair), (80, 30, 0))

    def test_lite_recordings(self):
        idle = held.replay(EXAMPLES / "second-lift-idle-a4lite.log.gz", lambda _: None)
        self.assertIn("11/11 clear bands", idle)
        rows = trials(EXAMPLES / "second-lift-a4lite.log.gz")
        self.assertEqual([r.bottom for r in rows], [4, 3, 6, 7, 6, 5])
        self.assertIn("misplaced", rows[0].reason)
        self.assertIsNone(rows[0].window)
        for row in rows:
            self.assertEqual((row.screen, row.home, row.returns), (0, 0, 0))
        for row in rows[1:]:
            self.assertEqual((row.reason, row.projected, row.projected_home), (None, 0, 0))
        windows = [r.window for r in rows[1:]]
        self.assertEqual([w.scans for w in windows], [654, 662, 661, 661, 654])
        self.assertEqual(max(w.peak for w in windows), 40)
        self.assertEqual(min(w.margin for w in windows), 173)
        self.assertEqual(max(w.step for w in windows), 46)
        self.assertEqual(max(w.pair for w in windows), 39)
        self.assertEqual(max(w.local_pair for w in windows), 25)
