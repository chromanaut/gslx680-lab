"""Pin snapshot rotation, expiry and the controller's packed memory layout."""

from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest

from lab.baseline import starts
from lab.snapshot_probe import cases, states
from tools.distant_sim import verify_snapshots


class SnapshotProbeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = dict(cases())
        cls.trace = {name: list(states(rows)) for name, rows in cls.rows.items()}

    def test_rotation_and_exact_source(self):
        for length in (6, 7, 9, 10, 11, 12, 13, 31, 32, 33):
            name = f"quiet {length}"
            rows = self.rows[name]
            trace = self.trace[name][6:]
            for i in range(length):
                copies = list(range(0, i - 5, 3))
                phase, offset, count, slots = trace[i]
                self.assertEqual((offset, count), (280 * (len(copies) % 2), 2))
                self.assertEqual(phase, i + 1 if i < 9 else 10 + (i - 9) % 3)
                for n, source in enumerate(copies):
                    if n >= len(copies) - 2:
                        self.assertEqual(slots[n % 2], rows[6 + source][:140])
            frozen = trace[length:]
            if length < 10:
                self.assertTrue(all(not phase for phase, *_ in frozen))
                continue
            age = 10 + (length - 10) % 3
            for delay, (phase, offset, _, slots) in enumerate(frozen):
                if delay + age <= 32:
                    self.assertEqual(phase, -age - delay)
                    self.assertEqual(slots[offset // 280], rows[6 + length - age][:140])
                else:
                    self.assertEqual((phase, offset), (0, 0))

    def test_invalidations_and_rearming(self):
        for name in ("Home", "screen", "unshifted", "abrupt"):
            self.assertEqual([s[0] for s in self.trace[name][21:]], [0, *range(1, 10), 0])
        self.assertEqual([s[0] for s in self.trace["restart"][-12:]], [-10, *range(1, 11), -10])
        self.assertEqual([s[0] for s in self.trace["release"][19:23]], [-10, -11, 0, 1])
        self.assertEqual(self.trace["raw after freeze"][-1][:3], (0, 0, 0))
        self.assertTrue(all(not s[0] for s in self.trace["ordinary correction"]))

    def test_shift_change_resets_but_overflow_keeps_the_first_group(self):
        self.assertEqual([s[0] for s in self.trace["join"][6:]], [1, *range(1, 8)])
        self.assertEqual([s[0] for s in self.trace["overflow"][6:]], list(range(1, 9)))

    def test_recorded_approaches(self):
        for name, index, approach, source in (("margin-lifts-a4", 1, 561, 550),
                                               ("gentle-center-a4lite", 7, 604, 593)):
            frames = list(starts(name))[index][1]
            rows = [f.samples for f in frames]
            phase, offset, _, slots = list(states(rows[:approach - 16]))[-1]
            self.assertEqual(phase, source - approach)
            self.assertEqual(slots[offset // 280], rows[source - 17][:140])

    def test_verifier_rejects_bad_phase_padding_and_grid(self):
        rows = self.rows["quiet 10"][:13]
        data = bytearray()
        for phase, offset, count, grids in states(rows):
            data.extend(struct.pack(">iIII", phase, offset, count, 0xa5a5a5a5))
            for grid in grids:
                data.extend(b"\xa5" * 280 if grid is None else b"".join(
                    struct.pack(">hh", b, a) for a, b in zip(grid[::2], grid[1::2], strict=True)))
        with TemporaryDirectory() as tmp:
            out = Path(tmp)
            (out / "snapshots").write_bytes(data)
            verify_snapshots(out, "good", rows)
            for index in (0, 12, -560, -1):
                bad = data.copy()
                bad[index] ^= 1
                (out / "snapshots").write_bytes(bad)
                with self.assertRaisesRegex(ValueError, "snapshot"):
                    verify_snapshots(out, "bad", rows)
