from dataclasses import replace
import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import held
from lab.baseline import starts, starts_from_log
from lab.centered_retaps import compare, coverage, interval, shorten
from lab.paths import EXAMPLES
from lab.retap_confirm import replay as checks
from lab.retap_timing import replay
from lab.short_gap import wide_tap


class CenteredRetapTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.trials = []
        for start, frames in list(starts("follow-touch-a4"))[1::2]:
            _, end = wide_tap(frames)
            cls.trials.append((start, frames[:end + 24]))

    def test_follow_retaps_protocol(self):
        # Reuse a complete wire exchange, ending just before the gentle hold.
        # Exercise all eight resets without inventing a new hardware recording.
        with gzip.open(EXAMPLES / "follow-touch-a4.log.gz", "rt") as log:
            lines = list(log)
        first = next(i for i, line in enumerate(lines) if line.startswith("f "))
        trial = lines[1:first + 1 + len(self.trials[0][1])]
        with TemporaryDirectory() as directory:
            path = Path(directory) / "fixture.log"
            path.write_text("follow-retaps\n" + "".join(trial) * 8 + "end\n")
            cues = []
            self.assertEqual(held.replay(path, cues.append), "follow retaps  8/8 clean retaps")
            self.assertEqual(cues.count("Again"), 8)
            self.assertEqual(sum(c.endswith("Hold center") for c in cues), 8)
            data = list(starts_from_log(path, expected="follow-retaps"))
            self.assertEqual(len(data), 16)
            self.assertTrue(all(interval(fs) == (9, 126, 129) for _, fs in data[1::2]))
            with self.assertRaisesRegex(ValueError, "expected"):
                list(starts_from_log(path, expected="follow-idle"))

    def test_return_coverage_and_bank_parity(self):
        for (start, frames), channel in zip(self.trials, [62, 92, 46, 52, 82, 46], strict=True):
            gap, begin, end = interval(frames)
            self.assertEqual(coverage(start, frames[begin:end]), {channel: 8})
            for remove in (2, 4):
                rows, a, b = shorten(frames, remove)
                self.assertEqual((a, b), (begin - remove, end - remove))
                self.assertEqual([f.scan for f in rows], list(range(17, 17 + len(rows))))
                for actual, moved in zip(frames[begin:], rows[a:], strict=True):
                    self.assertEqual(moved.scan % 2, actual.scan % 2)
                    self.assertEqual(moved.samples, actual.samples)
                self.assertNotIn("controller", compare(start, frames, remove=remove))
            for remove in (0, 1, gap, 10):
                with self.assertRaises(ValueError):
                    shorten(frames, remove)

    def test_no_distinct_retap(self):
        start, frames = self.trials[0]
        _, begin, _ = interval(frames)
        self.assertIsNone(interval(frames[:begin]))
        self.assertIn("unresolved", compare(start, frames[:begin]))
        with self.assertRaisesRegex(ValueError, "reference peak"):
            coverage(start, [replace(frames[begin], peak=0)])

    def test_five_scan_losses(self):
        for n, (start, frames) in enumerate(self.trials, 1):
            for remove in (2, 4):
                rows, begin, end = shorten(frames, remove)
                variants = checks(start, rows)
                timed = replay(start, rows)["Sustained"]
                expected = (end - begin if remove == 2 else [0, 4, 0, 0, 0, 1][n - 1])
                for result in (variants["Five"], timed):
                    self.assertEqual(sum(result.screen[begin:end]), expected)
                    self.assertFalse(any(result.screen[:begin] + result.screen[end:]))
                if n in (1, 5) and remove == 4:
                    self.assertTrue(all(variants["Pair"].screen[begin:end]))
                    self.assertFalse(variants["Away"].screen[begin])
