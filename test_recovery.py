import gzip
from itertools import groupby
from pathlib import Path
import unittest

import held
from recovery import CLOSED, Recovery


EXAMPLES = Path(__file__).with_name("examples")


class RecoveryTests(unittest.TestCase):
    def test_stable_drop(self):
        rule = Recovery(3)
        for scan in range(65, 72):
            rule.step(scan, [-600, -244, 0])
            self.assertEqual(rule.shift, [0, 0, 0])
        self.assertEqual(rule.step(72, [-536, -180, 0]), 0)
        self.assertEqual(rule.state, 72)
        self.assertEqual(rule.shift, [472, 116, 0])
        self.assertEqual(rule.step(73, [-292, -100, 0]), 180)
        for scan in range(74, 700):
            rule.step(scan, [-900, -900, -900])
        self.assertEqual(rule.shift, [472, 116, 0])

    def test_reject_unstable_or_isolated_changes(self):
        for sample in ([-500, -179], [-500, -1537], [-500, -565]):
            rule = Recovery(2)
            for scan in range(65, 72):
                rule.step(scan, [-500, -500])
            rule.step(72, sample)
            self.assertEqual(rule.shift, [0, 0])
            self.assertEqual(rule.state, 0)

    def test_close_without_adjusting(self):
        for reason in ("broad", "late", "contact"):
            rule = Recovery(14)
            for scan in range(65, 578):
                if reason == "broad":
                    rule.step(scan, [-500] * 14)
                elif reason == "late":
                    rule.step(scan, [0] * 14)
                else:
                    # A held contact must stay visible even with a nearby negative signal.
                    self.assertEqual(rule.step(scan, [180, -500, -500] + [0] * 11), 180)
            for scan in range(578, 600):
                rule.step(scan, [-500, -500] + [0] * 12)
            self.assertEqual(rule.state, CLOSED)
            self.assertFalse(any(rule.shift))

    def test_inconsistent_telemetry(self):
        with self.assertRaisesRegex(ValueError, "peak"):
            Recovery(2).step(65, [12, 0], 11)
        with self.assertRaisesRegex(ValueError, "state"):
            Recovery(2).step(65, [0, 0], 65 << 16)

    def test_original_recordings(self):
        for mode, original in (("idle", 10), ("touch", 7)):
            path = EXAMPLES / f"held-{mode}.log.gz"
            self.assertIn(f"{original}/10 clean", held.replay(path, lambda _: None))
            self.assertEqual(held.replay(path, lambda _: None, model=True), f"model {mode}  10/10 clean trials")

    def test_lite_recordings(self):
        for suffix in ("idle", "idle-2", "idle-3", "touch"):
            path = EXAMPLES / f"recovery-{suffix}.log.gz"
            mode = suffix.split("-")[0]
            messages = []
            self.assertEqual(held.replay(path, messages.append), f"recovery {mode}  10/10 clean trials")
            if mode == "touch":
                self.assertEqual(sum("0 early reports" in m for m in messages), 10)
                self.assertEqual(sum("correction scan" in m for m in messages), 10)
                with self.assertRaisesRegex(ValueError, "original"):
                    held.replay(path, model=True)

    def test_lift_and_tap_timing(self):
        with gzip.open(EXAMPLES / "recovery-touch.log.gz", "rt") as log:
            self.assertEqual(next(log).strip(), "recover-touch")
            reference = held.Start(next(log).strip(), recover=True).means
            trials = []
            states = []
            peaks = []
            for line in log:
                if line.startswith("{"):
                    start = held.Start(line.strip(), reference, recover=True)
                    trials.append([])
                    states.append({})
                    peaks.append({})
                elif trials and line.startswith(")"):
                    frame = start.frame(line.strip())
                    trials[-1].append(frame)
                    word = int(line.split()[4], 16)
                    states[-1][frame.scan], peaks[-1][frame.scan] = divmod(word, 65536)
        uncorrected = []
        self.assertEqual(len(trials), 10)
        for frames, state, peak in zip(trials, states, peaks, strict=True):
            # The next hold can begin at the tail of this recording.
            hold, clear, tap, release, *_ = [list(g) for _, g in groupby(frames, lambda f: f.down)]
            self.assertTrue(hold[0].down)
            self.assertTrue(all(f.point is None for f in hold + clear + release))
            self.assertTrue(all(isinstance(f.point, tuple) for f in tap))
            self.assertIn(state[tap[0].scan] - clear[0].scan, (7, 8))
            self.assertTrue(all(peak[f.scan] == f.delta for f in tap))
            uncorrected.append(max(f.raw for f in tap))
        self.assertEqual(uncorrected, [123, 164, 80, 100, 220, 253, 192, 347, 158, 240])
