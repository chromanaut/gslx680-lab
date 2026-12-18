import gzip
from io import StringIO
from pathlib import Path
import unittest
from unittest.mock import patch

from reports import decode
from run import capture_coordinates
from view import analyze, load, locate


RECORDING = Path(__file__).with_name("examples") / "controller.log.gz"


class ReportTests(unittest.TestCase):
    def test_controller_recording(self):
        # Loading checks every sequence number, checksum and position against Python.
        frames, peaks = analyze(load(RECORDING))
        self.assertEqual(len(frames), 1451)
        self.assertEqual((frames[0][1], frames[-1][1]), (87, 4951))
        points = [point for point, _ in locate(frames)]
        self.assertEqual(points.count(None), 1130)
        self.assertEqual(points.count("bezel"), 59)
        self.assertEqual([points[i] for i in peaks], [
            (304, 503), (76, 104), (552, 107), (540, 815), (115, 821),
            (548, 468), (341, 851), "bezel",
        ])
        horizontal = [p for f, p in zip(frames, points) if 55 <= f[0] < 59 and p]
        vertical = [p for f, p in zip(frames, points) if 60 <= f[0] < 64 and p]
        self.assertEqual((horizontal[0][0], horizontal[-1][0]), (56, 601))
        down = [p[1] for p in vertical if p != "bezel"]
        self.assertEqual((down[0], down[-1], vertical[-1]), (32, 864, "bezel"))

    def test_invalid_reports(self):
        with gzip.open(RECORDING, "rt") as log:
            reply = next(log).strip().split(" ", 1)[1]
        sequence, point, delta = decode(reply, 0)
        self.assertIsNone(point)
        self.assertEqual(len(delta), 141)
        with self.assertRaisesRegex(ValueError, "stale"):
            decode(reply, sequence)
        with self.assertRaisesRegex(ValueError, "invalid"):
            decode(reply[:-1], 0)
        for index, value, error in ((1, "00000040", "stale"), (2, "ffffffff", "reported"),
                                    (3, "00000000", "checksum"), (-1, "ffff0000", "checksum")):
            words = reply.split()
            words[index] = value
            with self.subTest(index=index), self.assertRaisesRegex(ValueError, error):
                decode(" ".join(words), 0)

    def test_capture(self):
        with gzip.open(RECORDING, "rt") as log:
            replies = [next(log).strip().split(" ", 1)[1] for _ in range(2)]
        output = StringIO()
        output.name = "capture.log"
        with (patch("run.command", side_effect=replies) as command,
              patch("run.check", side_effect=[87, 100]) as check,
              patch("run.time.monotonic", side_effect=[0, 0, .06, .06, .12, 6]),
              patch("sys.stdout", new=StringIO())):
            capture_coordinates(None, output, 6)
        self.assertEqual([c.args[1:] for c in check.call_args_list], [(">", "47534c37"), ("S", "47534c37")])
        self.assertEqual([c.args[1] for c in command.call_args_list], ["R", "R"])
        self.assertEqual(output.getvalue().splitlines(), ["0.0600 " + replies[0], "0.1200 " + replies[1]])
