from contextlib import redirect_stdout
from dataclasses import replace
import gzip
from io import StringIO
import unittest
from unittest.mock import Mock

import run
from lab import first_taps, gestures, starts
from lab.paths import EXAMPLES


def rows(mode, device="a4"):
    with gzip.open(EXAMPLES / f"first-taps-{mode}-{device}.log.gz", "rt", encoding="ascii") as log:
        return log.read().splitlines()


class FirstTapTests(unittest.TestCase):
    def test_capture_and_replay(self):
        for mode, device, commands in (
            ("idle", "a4", [18, 2]), ("touch", "a4", [18, 2, 2, 18]),
            ("second-touch", "a4", [15, 15]), ("second-touch", "a4lite", [15, 15]),
        ):
            data = rows(mode, device)
            result = first_taps.verify(data)
            port = Mock()
            port.readline.side_effect = [(line + "\n").encode() for line in data[1:-1]]
            log, cues = StringIO(), StringIO()
            with redirect_stdout(cues):
                run.capture_first_taps(port, log, mode)
            self.assertEqual(log.getvalue().splitlines(), data)
            self.assertEqual([call.args[0] for call in port.write.call_args_list],
                             [bytes([cmd]) for cmd in commands])
            actions = [line for line in cues.getvalue().splitlines() if line.startswith("Action:")]
            if mode == "idle":
                self.assertEqual(actions, [])
                self.assertEqual(result.count("1025 clear scans"), 2)
            else:
                self.assertEqual(actions, [f"Action: {cue}" for cue in first_taps.CUES.values()] * len(commands))
                self.assertEqual(result.count("4/4 clean taps"), len(commands))

    def test_second_rejects_mean_recordings(self):
        # Extract the two eight-sample trials with the same report numbers.
        size = starts.FULL + 2
        data = ["second-touch", *rows("touch")[1 + size:1 + 3 * size], "DONE"]
        with self.assertRaisesRegex(ValueError, "trial end"):
            first_taps.verify(data)

    def test_invalid_capture(self):
        data = rows("idle")
        for bad in (data[:-1], data + ["DONE"], data[:1] + data[starts.FULL + 3:]):
            with self.assertRaises(ValueError):
                first_taps.verify(bad)
        for index, column, value in ((2, 12, "ffff0000"), (2, 2, "1"), (starts.FULL + 1, 12, "00000000")):
            bad = data.copy()
            fields = bad[index].split()
            fields[column] = value
            bad[index] = " ".join(fields)
            with self.assertRaises(ValueError):
                first_taps.verify(bad)

    def test_missing_release_irq(self):
        data = rows("touch")
        frames = gestures.decode_frames(data[2:2 + starts.FULL], 25)
        release = next(i for i in range(1, len(frames)) if frames[i - 1].active and not frames[i].active)
        fields = data[2 + release].split()
        fields[2:4] = ["0", "0"]
        data[2 + release] = " ".join(fields)
        with self.assertRaisesRegex(ValueError, "pulse"):
            first_taps.verify(data)

    def test_tap_failures(self):
        frames = gestures.decode_frames(rows("touch")[2:2 + starts.FULL], 25)
        index = next(i for i, f in enumerate(frames) if f.active)
        contact = frames[index]
        for change in (dict(home=True), dict(cancel=True), dict(contacts={2: (320, 448)}),
                       dict(contacts={1: (32, 448)}), dict(contacts={1: (320, 448), 2: (300, 448)})):
            bad = frames.copy()
            bad[index] = replace(contact, **change)
            self.assertFalse(next(first_taps.score(bad))[0])
        for i in (24, index - 2, 270):
            bad = frames.copy()
            bad[i] = contact
            self.assertFalse(next(first_taps.score(bad))[0])
        missing = [replace(f, contacts={}) for f in frames]
        self.assertFalse(any(ok for ok, _ in first_taps.score(missing)))
