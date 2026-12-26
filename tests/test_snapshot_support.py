"""Experiment 164. Older-grid decisions stay separate from reported touches."""

from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from lab import margin_probe, snapshot_probe, snapshot_support as support
from lab.baseline import starts
from lab.snapshot_support import Decision
from tools.distant_sim import verify_snapshots, verify_support


class SnapshotSupportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = dict(support.cases())
        cls.trace = {name: list(support.observations(rows)) for name, rows in cls.rows.items()}

    def test_slot_selection_and_thresholds(self):
        for length in (10, 13):
            for passes in (True, False):
                name = f"slot {length} {passes}"
                self.assertEqual(self.trace[name][-1].decision, Decision.OLDER if passes else Decision.REJECT)
        for name in ("half step", "witness 23"):
            self.assertEqual(self.trace[name][-1].decision, Decision.REJECT)
        for name in ("age 32", "witness 24"):
            self.assertEqual(self.trace[name][-1].decision, Decision.OLDER)
        for name in ("age 33", "Home resets", "ordinary wins", "abrupt", "unshifted"):
            self.assertFalse(any(o.decision for o in self.trace[name]))

    def test_current_priority_and_pending_reference(self):
        self.assertEqual([o.decision for o in self.trace["current wins"][-2:]], [Decision.CURRENT] * 2)
        pending, accepted = self.trace["pending"][-2:]
        self.assertEqual((pending.decision, accepted.decision), (Decision.REJECT, Decision.CURRENT))
        self.assertTrue(pending.held)
        self.assertEqual(pending.anchor, self.rows["pending"][-3][:140])
        self.assertEqual(accepted.anchor, pending.anchor)
        for neighbor in (144, 220):
            name = f"false hold {neighbor}"
            self.assertFalse(any(o.decision for o in self.trace[name]))
            self.assertEqual(sum(bool(f.report[0]) for f in margin_probe.predictions(self.rows[name])), 12)

    def test_candidate_runs_and_first_reports(self):
        for name, n, expected in (
            ("margin-lifts-a4", 1, ([(571, 571, 550), (574, 582, 550)], 575, None, 575)),
            ("gentle-center-a4lite", 1, ([(572, 591, 559)], 571, 572, 572)),
            ("gentle-center-a4lite", 4, ([(605, 625, 593)], 603, 611, 606)),
            ("slow-pairs-a4lite", 3, ([(590, 611, 579)], 589, 592, 591)),
        ):
            with self.subTest(name=name, trial=n):
                frames = list(starts(name))[2 * n - 1][1]
                trace = [o.decision for o in support.observations(f.samples for f in frames)]
                self.assertEqual(support.compare(frames, trace), expected)

    def test_corrupted_observer_and_reference_are_rejected(self):
        rows = self.rows["pending"]
        active, saved = bytearray(), bytearray()
        for obs, (phase, offset, count, grids) in zip(self.trace["pending"], snapshot_probe.states(rows), strict=True):
            anchor = obs.anchor or (0,) * 140
            active.extend(struct.pack(">140hI", *(anchor[i ^ 1] for i in range(140)), obs.held))
            saved.extend(struct.pack(">iIII", phase, offset, count, obs.decision))
            for grid in grids:
                saved.extend(b"\xa5" * 280 if grid is None else struct.pack(
                    ">140h", *(grid[i ^ 1] for i in range(140))))
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "active").write_bytes(active)
            (out / "snapshots").write_bytes(saved)
            decisions = verify_support(out, "pending", rows)
            verify_snapshots(out, "pending", rows, decisions=decisions)
            saved[-576 + 15] ^= 1
            (out / "snapshots").write_bytes(saved)
            with self.assertRaisesRegex(ValueError, "snapshot"):
                verify_snapshots(out, "pending", rows, decisions=decisions)
            for index in (-1, -5):
                bad = active.copy()
                bad[index] ^= 1
                (out / "active").write_bytes(bad)
                with self.assertRaisesRegex(ValueError, "active reference"):
                    verify_support(out, "pending", rows)
