from contextlib import redirect_stdout
import gzip
from io import StringIO
import unittest
from unittest.mock import Mock, patch

from lab import baseline, held
from lab.lift_replay import intervals
from lab.paths import EXAMPLES
from lab.recovery import CLOSED, Recovery
from run import capture_held


RECORDING = EXAMPLES / "recovery-window.log.gz"


class WindowTests(unittest.TestCase):
    def test_recording(self):
        messages = []
        result = held.replay(RECORDING, messages.append, compare=True)
        expected = [(5, 2), (5, 2), (6, 2), (5, 3), (6, 3), (6, 3), (6, 3), (6, 3)]
        for line, (quick, long) in zip(result.splitlines(), expected, strict=True):
            self.assertIn(f"{quick}/6 quick, {long}/3 long clean trials, 0 unresolved", line)
        rows = [m for m in messages if m.startswith("First clear")]
        self.assertEqual(len(rows), 9)
        self.assertTrue(all("early reports 0" in m for m in rows))
        self.assertEqual([i for i, row in enumerate(rows, 1) if row.endswith("failed")], [5, 7])
        self.assertIn("tap scans 173-176, gap 7, correction 184", rows[4])
        self.assertIn("reference peak 754, controller peak 170", rows[4])
        self.assertIn("tap scans 876-880, gap 126, correction closed at 577", rows[6])
        self.assertIn("reference peak 734, controller peak 168", rows[6])
        with self.assertRaisesRegex(ValueError, "recover-window"):
            held.replay(EXAMPLES / "recovery-touch.log.gz", compare=True)

    def test_six_idle(self):
        path = EXAMPLES / "six-idle.log.gz"
        messages = []
        self.assertEqual(held.replay(path, messages.append), "six-scan recovery idle  30/30 clean trials")
        self.assertEqual(messages[0], "Idle reference stayed clear through scan 1089")
        lines = gzip.decompress(path.read_bytes()).decode("ascii").splitlines()
        self.assertEqual(sum(line.startswith("|") for line in lines), 31)
        peaks = [int(line.split()[4], 16) & 0xffff for line in lines if line.startswith(")")]
        self.assertEqual((len(peaks), max(peaks)), (1025 + 30 * 96, 26))
        with self.assertRaisesRegex(ValueError, "startup sums"):
            held.experiment("recover-idle", lambda op: lines[1], messages.append)
        # Closing one scan early is inconsistent with the extended idle control.
        replies = iter(line.replace(" 00000000 00000000 ", " 00000000 ffff0000 ", 1)
                       if line.startswith(") 1088 ") else line for line in lines[1:])
        with self.assertRaisesRegex(ValueError, "idle search"):
            held.experiment("six-idle", lambda op: next(replies), messages.append)

    def test_six_window(self):
        messages = []
        result = held.replay(EXAMPLES / "six-window.log.gz", messages.append, compare=True)
        expected = [(4, 2), (4, 1), (4, 1), (4, 2), (4, 2), (6, 2), (4, 2), (6, 2)]
        for line, (quick, long) in zip(result.splitlines(), expected, strict=True):
            self.assertIn(f"{quick}/6 quick, {long}/3 long clean trials, 0 unresolved", line)
        rows = [m for m in messages if m.startswith("First clear")]
        self.assertEqual(len(rows), 9)
        self.assertTrue(all("early reports 0" in row for row in rows))
        self.assertEqual([i for i, row in enumerate(rows, 1) if row.endswith("failed")], [1, 6, 8])
        self.assertIn("tap scans 170-172, gap 6, correction 179", rows[0])
        self.assertIn("tap scans 169-171, gap 6, correction 178", rows[5])
        self.assertIn("tap scans 827-830, gap 99, correction 733", rows[7])
        self.assertIn("reference peak 473, controller peak 118", rows[7])

    def test_retaps_with_one_settling_scan(self):
        # Each tap starts one scan after the five-sample model commits.
        # Reconstruct both timings from the original differences.
        cases = [
            ("six", 1, range(170, 173), 80, 541),
            ("six", 6, range(169, 172), 157, 585),
            ("five", 2, range(164, 168), 81, 719),
            ("five", 6, range(166, 169), 13, 611),
        ]
        for mode, trial, tap, six, five in cases:
            tag = held.MODES[mode + "-window"]
            rules = [Recovery(20, stable=n, window=1024, join=True) for n in (6, 5)]
            peaks = []
            with gzip.open(EXAMPLES / f"{mode}-window.log.gz", "rt") as log:
                index = -1
                for line in log:
                    if line.startswith(tag):
                        index += 1
                        start = held.Start(line.strip(), tag=tag)
                    elif index == trial and line.startswith(")"):
                        frame = start.frame(line.strip())
                        values = [rule.step(frame.scan, frame.samples) for rule in rules]
                        if frame.scan in tap:
                            peaks.append(values)
                            self.assertEqual(rules[1].state, tap.start - 1)
                            self.assertEqual(frame.full, values[1] if mode == "five" else values[0])
            self.assertEqual(len(peaks), len(tap))
            self.assertEqual([max(column) for column in zip(*peaks)], [six, five])

    def test_six_channel_at_lift(self):
        # Trial 8 committed on other channels. Channel 62 settled one scan later.
        with gzip.open(EXAMPLES / "six-window.log.gz", "rt") as log:
            trial = -1
            samples = {}
            for line in log:
                if line.startswith("|"):
                    trial += 1
                    if trial == 8:
                        start = held.Start(line.strip(), tag="|")
                elif trial == 8:
                    frame = start.frame(line.strip())
                    samples[frame.scan] = frame.samples[2]
        self.assertEqual(start.decision, 733)
        self.assertEqual(start.rule.shift[2], 0)
        self.assertEqual([samples[i] for i in range(728, 735)], [-336, -418, -406, -404, -404, -401, -410])
        self.assertEqual(max(samples[i] for i in range(827, 831)), 118)

    def test_capture(self):
        for mode in ("recovery", "six", "join", "five"):
            path = EXAMPLES / f"{mode}-window.log.gz"
            with self.subTest(path=path):
                self.check_capture(path)

    def test_short_retaps(self):
        messages = []
        result = held.replay(EXAMPLES / "short-retaps-a4.log.gz", messages.append)
        self.assertEqual(result, "short baseline retaps  4/6 quick, 1/4 long clean trials, 1 unresolved")
        self.assertIn("Screen scans 127-131, 4 within reference, 1 outside", messages)
        self.assertIn("Screen scans 804-808, 0 within reference, 5 outside", messages)
        self.assertIn("Before retap, first point (299, 842) at scan 73, 29/48 reports on bottom row", messages)

        repeat = EXAMPLES / "short-retaps-a4-repeat.log.gz"
        self.check_capture(repeat, short=True)
        messages = []
        result = held.replay(repeat, messages.append)
        self.assertEqual(result, "short baseline retaps  6/6 quick, 4/4 long clean trials, 0 unresolved")
        self.assertEqual(sum("early reports 0, contacts 1, clean" in m for m in messages), 10)
        self.assertEqual(sum(m.startswith("Corrections at ") for m in messages), 10)

    def test_second_retaps_and_following_holds(self):
        path = EXAMPLES / "second-retaps-a4.log.gz"
        self.check_capture(path, short=True)
        messages = []
        result = held.replay(path, messages.append)
        self.assertEqual(result, "second-lowest retaps  6/6 quick, 4/4 long clean trials, 0 unresolved")
        self.assertEqual(sum("early reports 0, contacts 1, clean" in m for m in messages), 10)
        self.assertEqual(sum(m.startswith("Corrections at ") for m in messages), 10)
        holds = [m for m in messages if m.startswith("Before reset ")]
        self.assertEqual(len(holds), 10)
        self.assertEqual(sum("screen 16/16, runs 1, Home 0" in m for m in holds), 8)
        self.assertEqual(holds[4], "Before reset 5, scans 251-266, screen 7/16, runs 2, Home 0")
        self.assertEqual(holds[5], "Before reset 6, scans 257-272, screen 15/16, runs 1, Home 0")

    def test_lite_second_retaps_and_following_holds(self):
        path = EXAMPLES / "second-retaps-a4lite.log.gz"
        self.check_capture(path, short=True)
        result = held.replay(path, lambda _: None)
        self.assertEqual(result, "second-lowest retaps  6/6 quick, 4/4 long clean trials, 0 unresolved")
        rounds = list(baseline.starts("second-retaps-a4lite"))
        self.assertEqual(len(rounds), 11)
        lengths = []
        for n, (_, frames) in enumerate(rounds[1:], 1):
            (begin, end), stop = intervals(frames, n == 10)
            lengths.append(end - begin)
            self.assertEqual([i for i, f in enumerate(frames[:stop]) if f.point is not None],
                             list(range(begin, end)))
            self.assertFalse(any(f.home for f in frames))

        self.assertEqual(lengths, [3, 5, 5, 4, 4, 3, 20, 5, 4, 5])
        # A new hold still uses the previous trial's correction until reset.
        misses = []
        for n, (start, frames) in enumerate(rounds[:-1], 1):
            hold = frames[-16:]
            self.assertTrue(all(f.down and not f.home for f in hold))
            self.assertTrue(all(f.point is not None for f in hold[1:]))
            if hold[0].point is None:
                k = start.channels.index(67)
                self.assertEqual(hold[0].samples[k] + start.rule.shift[k], hold[0].screen_peak)
                misses.append((n, hold[0].peak, hold[0].screen_peak, hold[1].screen_peak))
        self.assertEqual(misses, [(3, 218, 153, 487), (6, 226, 156, 472)])

    def test_split_after_partial_recovery(self):
        # Run zero is the untouched reference. The hold for trial five
        # still uses trial four's baseline and lift correction.
        frames = list(baseline.runs("second-retaps-a4"))[4]
        group = [f.samples[67 - 60] for f in frames if 125 <= f.scan <= 129]
        self.assertEqual(group, [-623, -645, -647, -624, -582])
        self.assertEqual(max(group) - min(group), 65)
        hold = frames[-16:]
        self.assertTrue(all(f.down and not f.home for f in hold))
        self.assertEqual([f.scan for f in hold if f.point], [259, 260, 262, 263, 264, 265, 266])
        self.assertEqual([f.screen_peak for f in hold[8:12]], [189, 185, 169, 180])

    def check_capture(self, path, *, short=False):
        lines = gzip.decompress(path.read_bytes()).decode("ascii").splitlines()
        log = StringIO()
        with (patch("run.command", side_effect=lines[1:-1]) as cmd, redirect_stdout(StringIO()) as out):
            capture_held(None, log, lines[0])
        self.assertEqual(log.getvalue().splitlines(), lines)
        wire = {"8": "\x06", "S": "\x08"}
        expected = [wire.get(line[0], line[0]) for line in lines[1:-1]]
        self.assertEqual([call.args[1] for call in cmd.call_args_list], expected)
        self.assertEqual(out.getvalue().splitlines().count("Again"), 6)
        self.assertEqual(out.getvalue().splitlines().count("Lift"), 4 if short else 3)
        self.assertEqual(out.getvalue().splitlines().count("Tap the same spot once"), 4 if short else 3)

    def test_no_distinct_retap(self):
        start = Mock()
        start.frame.side_effect = [Mock(down=True)] * 24 + [Mock(down=False)] * 217
        messages = []
        self.assertIsNone(held.window_trial(start, lambda op: "", messages.append, False))
        self.assertIn("Unresolved", messages[-1])

    def test_last_eligible_scan(self):
        for stable, window in ((8, 512), (6, 512), (8, 1024), (6, 1024), (5, 1024)):
            last = 64 + window
            for offset in (0, 1):
                rule = Recovery(2, stable=stable, window=window)
                for scan in range(65, last + 1 + offset):
                    value = -600 if scan > last - stable + offset else 0
                    peak = rule.step(scan, [value, value])
                    self.assertLess(peak, 180)
                self.assertEqual(rule.state, CLOSED if offset else last)
                self.assertEqual(rule.step(last + 1 + offset, [0, 0]), 0 if offset else 536)
