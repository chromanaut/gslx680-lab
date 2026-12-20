import gzip
from itertools import groupby, pairwise
import json
from math import dist
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import gestures


EXAMPLES = Path(__file__).with_name("examples")


class GestureTests(unittest.TestCase):
    def test_html_preserves_ids_and_home(self):
        frames = gestures.load(EXAMPLES / "gestures-touch-a4.log.gz")
        with TemporaryDirectory() as tmp:
            out = Path(tmp) / "replay.html"
            gestures.render(frames, out)
            data = json.loads(out.read_text().split("const rows=", 1)[1].split(";", 1)[0])
        self.assertEqual(len(data), 4860)
        self.assertEqual(data[2497 - 65][1:6], [2497, None, [583, 428], 2, False])
        self.assertEqual(data[4222 - 65][1:6], [4222, [314, 418], None, 1, True])

    def test_live_idle(self):
        for device in ("a4", "a4lite"):
            frames = gestures.load(EXAMPLES / f"gestures-idle-{device}.log.gz")
            self.assertEqual(len(frames), 810)
            self.assertFalse(any(f.width or f.active for f in frames))

    def test_reject_incomplete_or_inconsistent_capture(self):
        with gzip.open(EXAMPLES / "gestures-touch-a4.log.gz", "rt", encoding="ascii") as log:
            mode = log.readline().strip()
            rows = log.read().splitlines()
        for scan, column, value in (
            (658, 2, "0"),            # no rise
            (755, 3, "0"),            # no release fall
            (1129, 10, "00000000"),   # stale slot
            (1129, 13, "00020000"),   # missing channel keys
            (1129, 16, "00000000"),   # missing centroid
            (2497, 5, "11d40247"),    # ID 2 changed to 1
            (3851, 11, "00000000"),   # missing Home flag
        ):
            changed = rows.copy()
            fields = changed[scan - 65].split()
            self.assertNotEqual(fields[column], value)
            fields[column] = value
            changed[scan - 65] = " ".join(fields)
            with self.assertRaises(ValueError):
                gestures.verify(mode, changed)
        with self.assertRaisesRegex(ValueError, "incomplete"):
            gestures.verify(mode, rows[:-1])

    def test_recorded_sequences(self):
        for device, pulses, counts, changes, survivors, overlap in (
            ("a4", 3268, [1368, 146], [7, 1], [236, 182], 198),
            ("a4lite", 3384, [1408, 154], [45, 1], [250, 179], 221),
        ):
            frames = gestures.load(EXAMPLES / f"gestures-touch-{device}.log.gz")
            self.assertEqual(sum(bool(f.width) for f in frames), pulses)
            self.assertFalse(any(f.cancel for f in frames))
            self.assertFalse(frames[-1].active)
            swipe, pinch, reverse, home = [list(g) for active, g in groupby(frames, lambda f: f.active) if active]
            self.assertTrue(all(list(f.contacts) == [1] and not f.home for f in swipe))
            self.assertGreater(swipe[-1].contacts[1][0] - swipe[0].contacts[1][0], 500)

            for i, run in enumerate((pinch, reverse)):
                # The first finger (ID 1) starts on the left, then on the right.
                self.assertFalse(any(f.home for f in run))
                segments = [(ids, list(group)) for ids, group in groupby(run, lambda f: sorted(f.contacts))]
                self.assertEqual([ids for ids, _ in segments], [[1], [1, 2], [2]])
                pair = segments[1][1]
                self.assertEqual(len(pair), counts[i])
                self.assertTrue(all(f.contacts[i+1][0] < f.contacts[2-i][0] for f in pair))
                self.assertEqual(sum(a.strongest != b.strongest for a, b in pairwise(pair)), changes[i])
                self.assertEqual(len(segments[2][1]), survivors[i])
                if i == 0:
                    distances = [dist(f.contacts[1], f.contacts[2]) for f in pair]
                    self.assertGreater(min(distances[0], distances[-1]), 450)
                    self.assertLess(min(distances), 160)

            self.assertTrue(all(f.home for f in home))
            self.assertEqual([ids for ids, _ in groupby(home, lambda f: list(f.contacts))], [[], [1], []])
            self.assertEqual(sum(bool(f.contacts) for f in home), overlap)
