"""Experiment 165. Pin eight-scan retention and its effects on real reports."""

from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from lab import approach_wait, margin_probe, reference_window, snapshot_support
from lab.baseline import starts
from lab.snapshot_support import Decision
from tools.distant_sim import verify_support


class WaitTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = dict(approach_wait.cases())

    def ages(self, name):
        model = approach_wait.Wait()
        return [model.age for obs in snapshot_support.observations(self.rows[name], model=model)][16:]

    def test_expiry_keeps_the_last_chance_to_report(self):
        for n in (7, 8, 9):
            name = f"wait {n}"
            self.assertEqual(self.ages(name), list(range(1, min(n, 8) + 1)) + [0] * (3 + int(n == 9)))
            rows = self.rows[name]
            out = list(approach_wait.predictions(rows))
            self.assertEqual([f.pulse for f in out[-3:]], [n <= 8, n <= 8, False])
            trace = list(snapshot_support.observations(rows, model=approach_wait.Wait()))
            self.assertEqual(trace[-3].decision, Decision.CURRENT if n <= 8 else Decision.OLDER)
            self.assertEqual(bool(out[-3].report[0]), n <= 8)

    def test_weak_and_abrupt_approaches(self):
        self.assertEqual(self.ages("below 116"), [1, 0, 0])
        self.assertEqual(self.ages("shifted switch"), [1, 2, 0])
        self.assertEqual(self.ages("unshifted switch"), [1, 0, 0])
        self.assertEqual(self.ages("abrupt 31"), [0, 0, 0])
        self.assertEqual(self.ages("abrupt 32"), [1, 2, 0])
        for name in ("abrupt peak 63", "abrupt half step", "abrupt witness 23"):
            self.assertEqual(self.ages(name)[-1], 0)
        for name in ("abrupt peak 64", "abrupt witness 24"):
            self.assertEqual(self.ages(name)[-1], 1)

    def test_pending_release_and_home(self):
        self.assertEqual(self.ages("pending then wait"), [0, 1, 0, 0])
        self.assertEqual(self.ages("active release"), [0] * 4)
        self.assertEqual(self.ages("raw during wait"), [1, 0, 0, 0])
        self.assertEqual(self.ages("Home during wait"), [1, 2, 0, 0])
        frames = list(approach_wait.predictions(self.rows["Home during wait"]))[16:]
        self.assertEqual([(bool(f.report[0]), f.report[1]) for f in frames],
                         [(False, False), (False, True), (True, False), (False, False)])

    def test_pair_survivor_and_release(self):
        pair, solo, release, quiet = list(approach_wait.predictions(self.rows["wait pair"]))[-4:]
        self.assertEqual([label for label, _ in pair.report[0]], [1, 2])
        self.assertEqual(solo.report[0], pair.report[0][1:])
        self.assertEqual(release.report, ([], False, False))
        self.assertTrue(release.pulse)
        self.assertFalse(quiet.pulse)

    def test_recorded_returns(self):
        for name, n, old, new in (
            ("grid-onsets-a4", 6, (0, 0), (3, 1)),
            ("gentle-center-a4lite", 1, (127, 39), (411, 1)),
            ("margin-lifts-a4", 1, (0, 0), (0, 0)),
        ):
            with self.subTest(name=name, trial=n):
                frames = list(starts(name))[2 * n - 1][1]
                rows = [f.samples for f in frames]
                for probe, counts in ((margin_probe, old), (approach_wait, new)):
                    result = reference_window.coverage(frames, list(probe.predictions(rows)))
                    self.assertEqual((result.hits, result.runs), counts)
                    self.assertFalse(result.late)

    def test_age_verifier_rejects_wrong_counter_with_identical_grid(self):
        rows = self.rows["wait 8"]
        model = approach_wait.Wait()
        data = bytearray()
        for obs in snapshot_support.observations(rows, model=model):
            anchor = obs.anchor or (0,) * 140
            age = -1 if model.reference.active else model.age
            data.extend(struct.pack(">140hIi", *(anchor[c ^ 1] for c in range(140)), obs.held, age))
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "active").write_bytes(data)
            verify_support(out, "good", rows, wait=True)
            data[24 * 288 - 1] = 7
            (out / "active").write_bytes(data)
            with self.assertRaisesRegex(ValueError, "wait state 7 vs 8"):
                verify_support(out, "bad", rows, wait=True)
