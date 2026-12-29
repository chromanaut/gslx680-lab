from contextlib import redirect_stdout
import gzip
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab import baseline, held
from lab.paths import EXAMPLES
from run import capture_held


def sums(a=0, b=0, index=0):
    words = [32000] * 40
    words[0] += 32 * a
    words[20] += 32 * b
    return f"( {index}" + "".join(f" {word:08x}" for word in words)


def frame(scan, delta, point=0):
    return f") {scan} {scan} {point:08x} {delta & 65535:08x}" + " 00000000" * 9


class HeldTests(unittest.TestCase):
    def test_recover_reference_in_each_bank(self):
        reference = held.Start(sums()).means
        start = held.Start(sums(700, 600), reference)
        lift = start.frame(frame(65, -700))
        self.assertEqual((lift.peak, lift.low, lift.down), (0, -700, False))
        tap = start.frame(frame(66, 16))
        self.assertEqual((tap.peak, tap.delta, tap.point, tap.down), (616, 16, None, True))
        other = held.Start(sums(700, 600, index=1), reference)
        self.assertEqual(other.frame(frame(65, -421)).peak, 179)
        self.assertTrue(other.frame(frame(66, -520)).down)

    def test_short_start(self):
        header = "8 0" + " 00001f43" * 21 + " 00001f44" * 21
        start = held.Start(header, tag="8")
        self.assertEqual(start.means, ([1000] * 21, [1001] * 21))
        self.assertEqual(start.rule.last_scan, 1040)
        with self.assertRaisesRegex(ValueError, "baseline sum"):
            held.Start(header.replace("00001f44", "0007fff9", 1), tag="8")
        with self.assertRaisesRegex(ValueError, "stale"):
            start.frame(") 65 65" + " 00000000" * 13)
        self.assertEqual(start.frame(") 17 17" + " 00000000" * 13).scan, 17)

    def test_second_start(self):
        header = "S 0" + " 00001f40" * 21 + " 00001f48" * 21
        start = held.Start(header, tag="S")
        self.assertEqual(start.means, ([1000] * 21, [1001] * 21))
        self.assertEqual(start.rule.last_scan, 1040)
        self.assertEqual(start.frame(") 17 17" + " 00000000" * 13).scan, 17)
        with self.assertRaisesRegex(ValueError, "scaled"):
            held.Start(header.replace("00001f48", "00001f47", 1), tag="S")
        for original, expected in (("8", "S"), ("S", "8")):
            with self.assertRaisesRegex(ValueError, "startup sums"):
                held.Start(original + header[1:], tag=expected)

    def test_short_idle(self):
        messages = []
        result = held.replay(EXAMPLES / "short-idle-a4.log.gz", messages.append)
        self.assertEqual(messages[0], "Idle reference stayed clear through scan 1041")
        self.assertEqual(result, "short baseline idle  30/30 clean trials")

    def test_second_idle(self):
        for device in ("a4", "a4lite"):
            messages = []
            result = held.replay(EXAMPLES / f"second-idle-{device}.log.gz", messages.append)
            self.assertEqual(messages[0], "Idle reference stayed clear through scan 1041")
            self.assertEqual(result, "second-lowest idle  30/30 clean trials")

    def test_invalid_samples(self):
        for bad in (sums(index=4), sums()[:-1], sums(65536)):
            with self.assertRaises(ValueError):
                held.Start(bad)
        for bad in (frame(66, 0), frame(65, 0)[:-1], frame(65, 180),
                    frame(65, 0).replace("65 65", "65 72")):
            with self.assertRaises(ValueError):
                held.Start(sums()).frame(bad)
        start = held.Start(sums())
        start.frame(frame(65, 0).replace("65 65", "65 67"))
        with self.assertRaisesRegex(ValueError, "stale"):
            start.frame(frame(66, 0))

    def test_home_during_screen_tap(self):
        start = held.Start("8 0" + " 00000000" * 42, tag="8")
        both = start.frame(") 17 17 814001c0 ffff00b4 000000b4" + " 00000000" * 9 + " 000000b4")
        self.assertTrue(both.down and both.home)
        self.assertEqual(held.score_tap([], [both]), (False, 0, 1))

    def test_score(self):
        screen = 0x014001c0
        for early, points, expected in ((0, [screen], True), (screen, [screen], False),
                                        (0, [0], False), (0, [0xffffffff], False),
                                        (0, [screen, 0, screen], False)):
            start = held.Start(sums(600, 600), held.Start(sums()).means)
            samples = [(0, early)] + [(0, 0)] * 23 + [(-600, 0)] * 24
            samples += [(0, p) for p in points] + [(-600, 0)] * 24
            rows = iter(frame(i, d, p) for i, (d, p) in enumerate(samples, 65))
            with self.subTest(early=early, points=points):
                self.assertEqual(held.check_tap(start, lambda op: next(rows), lambda msg: None, 1), expected)

    def test_single_decode_returns_the_validated_frames(self):
        path = EXAMPLES / "held-idle.log.gz"
        decode = held.Start.frame
        seen = []

        def observe(start, reply):
            frame = decode(start, reply)
            seen.append((start, frame))
            return frame

        with patch.object(held.Start, "frame", observe):
            starts = list(baseline.starts_from_log(path, expected="idle"))
        self.assertEqual([len(frames) for _, frames in starts], [32] + [96] * 10)
        returned = [(start, f) for start, frames in starts for f in frames]
        for (start, frame), (actual, value) in zip(seen, returned, strict=True):
            self.assertIs(actual, start)
            self.assertIs(value, frame)

    def test_replay_validates_before_yielding_and_does_not_cache(self):
        with TemporaryDirectory() as folder:
            path = Path(folder) / "recording.log"
            raw = gzip.decompress((EXAMPLES / "held-idle.log.gz").read_bytes())
            path.write_bytes(raw)
            with self.assertRaisesRegex(ValueError, "expected a touch recording"):
                next(baseline.starts_from_log(path, expected="touch"))
            self.assertEqual(len(list(baseline.starts_from_log(path))), 11)
            path.write_bytes(raw + b"extra")
            with self.assertRaisesRegex(ValueError, "extra data"):
                next(baseline.starts_from_log(path))
            path.write_bytes(raw[:raw.rindex(b"end")])
            with self.assertRaisesRegex(ValueError, "missing end"):
                next(baseline.starts_from_log(path))

    def test_recordings(self):
        for mode, count in (("idle", 10), ("touch", 7)):
            path = EXAMPLES / f"held-{mode}.log.gz"
            lines = gzip.decompress(path.read_bytes()).decode("ascii").splitlines()
            log = StringIO()
            with (patch("run.command", side_effect=lines[1:-1]) as cmd, redirect_stdout(StringIO())):
                capture_held(None, log, mode)
            self.assertEqual(log.getvalue().splitlines(), lines)
            self.assertEqual([call.args[1] for call in cmd.call_args_list], [line[0] for line in lines[1:-1]])
            messages = []
            self.assertEqual(held.replay(path, messages.append), f"{mode}  {count}/10 clean trials")
            if mode == "touch":
                missed = [m.split("/")[0] for m in messages if "0 reported contacts" in m]
                self.assertEqual(missed, ["2", "4", "5"])
                self.assertEqual(sum("0 early reports" in m for m in messages), 10)
                self.assertTrue(any("tap peaks 716/16," in m for m in messages))
            with TemporaryDirectory() as tmp:
                partial = Path(tmp) / "partial.log"
                partial.write_text("\n".join(lines[:-1]))
                with self.assertRaisesRegex(ValueError, "missing end"):
                    held.replay(partial, messages.append)
