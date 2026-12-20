from collections import Counter
from contextlib import redirect_stdout
import gzip
from io import StringIO
import unittest
from unittest.mock import Mock

import run
from lab import boundary, gestures
from lab.paths import EXAMPLES


def recording(mode):
    with gzip.open(EXAMPLES / f"boundary-{mode}-a4.log.gz", "rt", encoding="ascii") as log:
        return log.read().splitlines()


class BoundaryTests(unittest.TestCase):
    def test_schedule(self):
        controls = boundary.schedule("idle")
        self.assertEqual([t.command for t in controls], ["\x07a", "\x07b"])
        tests = boundary.schedule("touch")
        self.assertEqual(len(tests), 72)
        self.assertEqual(Counter(t.command for t in tests),
                         {f"\x07{chr(c)}": 3 for c in range(ord("c"), ord("z") + 1)})
        self.assertEqual(tests[0].marker, "B 47534c4c 1")
        self.assertEqual(tests[1].marker, "B 47534c4d 1")
        self.assertEqual(boundary.Trial(8, 220, 1).command, "\x07z")
        with self.assertRaises(ValueError):
            boundary.schedule("unknown")

    def test_paired_schedule(self):
        controls = boundary.schedule("paired-idle")
        self.assertEqual([t.command for t in controls], ["\x07A", "\x07b"])
        self.assertEqual([t.marker for t in controls], ["B 47534c4e 0", "B 47534c4d 0"])
        tests = boundary.schedule("paired-touch")
        self.assertEqual(len(tests), 72)
        self.assertEqual(Counter(t.command for t in tests if t.method == "paired"),
                         {f"\x07{chr(c)}": 3 for c in range(ord("B"), ord("M") + 1)})
        for a, b in zip(tests[::2], tests[1::2]):
            self.assertEqual((a.samples, b.samples), (8, 8))
            self.assertEqual(a.index, b.index)
            self.assertNotEqual(a.method, b.method)

    def test_overlap_schedule(self):
        controls = boundary.schedule("overlap-idle")
        self.assertEqual([t.command for t in controls], ["\x07A", "\x07N"])
        self.assertEqual([t.marker for t in controls], ["B 47534c4e 0", "B 47534c4f 0"])
        tests = boundary.schedule("overlap-touch")
        self.assertEqual(len(tests), 96)
        self.assertEqual(Counter(t.command for t in tests),
                         {f"\x07{chr(c)}": 3 for c in range(0x21, 0x41)})
        for a, b in zip(tests[::2], tests[1::2]):
            self.assertEqual({a.method, b.method}, {"paired", "second"})
            self.assertEqual(a.index, b.index)
            for trial in (a, b):
                index = ord(trial.command[1]) - 0x21
                self.assertEqual(trial.index, 13 + index // 2)
                self.assertEqual(trial.method, "second" if index % 2 else "paired")
                self.assertEqual(trial.strength, 400 if index < 16 else 220)
                self.assertEqual(-trial.offset, (4, 8, 9, 10, 12, 13, 14, 16)[index // 2 % 8])
                self.assertEqual((trial.end, trial.again), (4, 220))

    def test_bridge_rejects_simulation_only_settings(self):
        for trial in (boundary.Trial(8, -65, -4, "paired"), boundary.Trial(32, 220, -4, "paired")):
            with self.assertRaises(ValueError):
                _ = trial.command

    def test_recorded_overlap_limits(self):
        idle = boundary.verify(recording("overlap-idle"))
        self.assertEqual(list(idle.values()), [[(0, 0)], [(0, 0)]])
        results = boundary.verify(recording("overlap-touch"))
        self.assertEqual(len(results), 32)
        for trial, pairs in results.items():
            overlap = -trial.offset
            if trial.method == "second":
                outcome = "full" if overlap <= 12 else "split" if overlap == 13 else "miss"
                self.assertEqual(pairs, [(outcome, outcome)] * 3)
            elif overlap <= 8:
                self.assertEqual(pairs, [("full", "full")] * 3)
            elif overlap == 9:
                self.assertTrue(all(repeat == "split" for _, repeat in pairs))
        self.assertIn("first 0/0/3/0, repeat 0/0/3/0", boundary.summary(results))

    def test_overlap_release_interrupts(self):
        rows = recording("overlap-touch")
        for i, trial in enumerate(boundary.schedule("overlap-touch")):
            if trial.method != "second":
                continue
            start = 2 + i * (boundary.REPORTS + 3)
            frames = gestures.decode_frames(rows[start:start + boundary.REPORTS], 0, first_scan=17)
            releases = [j for j, f in enumerate(frames) if f.width and not f.active]
            if -trial.offset <= 12:
                self.assertEqual(releases, [4, 20])
            elif -trial.offset == 13:
                self.assertEqual(releases, [1, 3, 17, 19])
            else:
                self.assertEqual(releases, [])

    def test_capture(self):
        for mode in boundary.MODES:
            rows = recording(mode)
            port, log = Mock(), StringIO()
            port.readline.side_effect = [(row + "\n").encode() for row in rows[1:-1]]
            with redirect_stdout(StringIO()):
                run.capture_boundary(port, log, mode)
            self.assertEqual(log.getvalue().splitlines(), rows)
            self.assertEqual([c.args[0] for c in port.write.call_args_list],
                             [t.command.encode() for t in boundary.schedule(mode)])
        self.assertEqual(list(boundary.verify(recording("idle")).values()), [[(0, 0)], [(0, 0)]])

    def test_recorded_contacts(self):
        results = boundary.verify(recording("touch"))
        self.assertEqual(len(results), 24)
        for t, pairs in results.items():
            if t.samples == 8 and t.strength == 220 and t.offset < 0:
                first, again = zip(*pairs)
                self.assertEqual(first, ({-4: 0, -1: 2}.get(t.offset, 1),) * 3)
                splits = {-4: 2, -3: 3, -2: 2, -1: 1}[t.offset]
                self.assertEqual((again.count(1), again.count(2)), (3 - splits, splits))
            else:
                self.assertEqual(pairs, [(int(t.offset > -4), 1)] * 3)

    def test_paired_contacts_and_releases(self):
        self.assertEqual(list(boundary.verify(recording("paired-idle")).values()), [[(0, 0)], [(0, 0)]])
        rows = recording("paired-touch")
        results = boundary.verify(rows)
        self.assertEqual(len(results), 24)
        for trial, pairs in results.items():
            if trial.method == "paired" or trial.strength == 400 or trial.offset >= 0:
                self.assertEqual(pairs, [(int(trial.offset > -4), 1)] * 3)
            else:
                first, again = zip(*pairs)
                self.assertEqual(first, ({-4: 0, -1: 2}.get(trial.offset, 1),) * 3)
                splits = 2 if trial.offset == -2 else 3
                self.assertEqual((again.count(1), again.count(2)), (3 - splits, splits))
        # A contiguous response can still be short. Require every visible
        # scan of both pulses, followed by the release interrupt.
        for i, trial in enumerate(boundary.schedule("paired-touch")):
            if trial.method != "paired":
                continue
            start = 2 + i * (boundary.REPORTS + 3)
            frames = gestures.decode_frames(rows[start:start + boundary.REPORTS], 0, first_scan=17)
            expected = [trial.offset <= j < trial.offset + 4 or boundary.REPEAT <= j < boundary.REPEAT + 4
                        for j in range(boundary.REPORTS)]
            self.assertEqual([f.active for f in frames], expected)
            self.assertEqual([j for j, f in enumerate(frames) if f.width and not f.active],
                             ([trial.offset + 4] if trial.offset > -4 else []) + [boundary.REPEAT + 4])

    def test_split_has_two_release_pulses(self):
        rows = recording("touch")
        start = 2 + 14 * (boundary.REPORTS + 3)  # trial 15, +220 starting three scans early
        frames = gestures.decode_frames(rows[start:start + boundary.REPORTS], 0, first_scan=17)
        repeat = frames[16:20]
        self.assertEqual([f.peak for f in repeat], [213, 149, 208, 150])
        self.assertEqual([f.active for f in repeat], [True, False, True, False])
        self.assertTrue(all(f.width for f in repeat))
        for i in (17, 19):
            bad = rows.copy()
            fields = bad[start + i].split()
            fields[2:4] = ["0", "0"]
            bad[start + i] = " ".join(fields)
            with self.assertRaisesRegex(ValueError, "pulse"):
                boundary.verify(bad)

    def test_bad_control(self):
        rows = recording("idle")
        for bad in (rows[:-1], rows + ["DONE"], rows[:2] + rows[3:],
                    [row.replace("47534c4d", "47534c4c") for row in rows]):
            with self.assertRaises(ValueError):
                boundary.verify(bad)
