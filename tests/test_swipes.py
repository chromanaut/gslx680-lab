"""Experiment 184. Keep controller releases separate from menu decisions."""

from contextlib import redirect_stdout
import gzip
from io import StringIO
import unittest
from unittest.mock import Mock

import run
from lab import candidate_live, swipes
from lab.paths import EXAMPLES


def recording(name):
    with gzip.open(EXAMPLES / f"candidate-{name}-a4lite.log.gz", "rt", encoding="ascii") as log:
        return log.read().splitlines()


class SwipeTests(unittest.TestCase):
    def test_recordings(self):
        self.assertIn("1512 scans, 0 pulses", candidate_live.verify(recording("swipe-idle")))
        for name, expected, overlap in (("swipes", 332, 1), ("flicks", 113, 0)):
            rows = recording(name)
            pulses = screen = home = 0
            for style, frames in swipes.blocks(rows):
                for direction, window in swipes.trials(frames):
                    with self.subTest(style=style, direction=direction):
                        self.assertIn("runs 1,", swipes.describe(window))
                        points = [f.contacts[1] for f in window if f.contacts]
                        self.assertTrue(all(not f.cancel and len(f.contacts) <= 1 for f in window))
                        x, y = points[0]
                        dx, dy = points[-1][0] - x, points[-1][1] - y
                        distance = dict(down=dy, up=-dy, right=dx, left=-dx)[direction]
                        self.assertGreater(distance, 100)
                        screen += len(points)
                        home += sum(f.home for f in window)
                        pulses += sum(bool(f.width) for f in window)
            self.assertEqual((screen, pulses, home), (expected, expected + 12, overlap))

    def test_capture_and_cues(self):
        for mode, styles in swipes.SERIES.items():
            rows = recording(mode)
            port, log, cues = Mock(), StringIO(), StringIO()
            port.readline.side_effect = [(s + "\n").encode() for s in rows if s not in styles]
            with redirect_stdout(cues):
                for style in styles:
                    run.capture_candidate(port, log, style)
            self.assertEqual(log.getvalue().splitlines(), rows)
            self.assertEqual(port.write.call_count, 3)
            self.assertEqual(len(cues.getvalue().splitlines()), 12)

    def test_gap_is_visible_and_boundaries_are_checked(self):
        _, frames = next(swipes.blocks(recording("swipes")))
        _, down = next(swipes.trials(frames))
        start = next(i for i, f in enumerate(down) if f.active)
        down[start + 2] = down[0]
        self.assertIn("gaps [1]", swipes.describe(down))
        frames[list(swipes.CUES)[1]] = down[start]
        with self.assertRaisesRegex(ValueError, "cue boundary"):
            list(swipes.trials(frames))

    def test_incomplete_and_mixed_runs(self):
        rows = recording("flicks")
        with self.assertRaises(ValueError):
            list(swipes.blocks(rows[:-1]))
        with self.assertRaises(ValueError):
            list(swipes.blocks(["normal", *rows[1:]]))
        with self.assertRaises(ValueError):
            list(swipes.blocks([*rows, "END"]))
