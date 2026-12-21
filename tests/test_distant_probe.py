from io import BytesIO
import struct
import unittest

import run
from lab import distant_probe, held
from lab.baseline import starts_from_log
from lab.coordinates import THRESHOLD, centroid
from lab.distant_recovery import Distant
from lab.drift import HOME_FLAG
from lab.paths import EXAMPLES
from lab.recovery import CLOSED


def header(tag):
    return tag + " 0" + " 00001f40" * 282


def reading(scan, row, state, *, shifts=None, trace=""):
    values = [v + s for v, s in zip(row, shifts or (0,) * 141, strict=True)]
    peak = max(0, *values[:140])
    report = HOME_FLAG if values[140] >= THRESHOLD else 0
    if peak >= THRESHOLD:
        x, y = centroid(values, values.index(peak))
        report |= x << 16 | y
    words = struct.unpack("<71I", struct.pack("<142h", *row, 0))
    return (f") {scan} {scan + 1} {report:08x} {state:04x}{peak:04x} 0000c000"
            + "".join(f" {word:08x}" for word in words) + trace)


class DistantProbeTests(unittest.TestCase):
    def test_fixed_inputs_and_expected_shifts(self):
        data = distant_probe.input_pages()
        self.assertEqual(len(data), 8 * 32 * 129)
        expected = [
            (25, {52: 263, 57: 165, 62: 541, 67: 452}),
            (22, {62: 320, 67: 320}),
            (27, {62: 320, 67: 320, 72: 320}),
            (CLOSED, {}), (21, {140: 320}), (CLOSED, {}),
            (22, {8: 320, 9: 320}), (0, {}),
        ]
        for i, ((name, rows), (state, shifts)) in enumerate(zip(distant_probe.cases(), expected, strict=True)):
            with self.subTest(name=name):
                bank = data[i * 32 * 129:(i + 1) * 32 * 129]
                self.assertEqual(bank[::129], bytes(range(32, 64)))
                raw = b"".join(page for _, page in struct.iter_unpack("<B128s", bank))
                rule = Distant(tuple(range(141)), 16)
                for j, row in enumerate(rows):
                    self.assertEqual(struct.unpack_from("<142h", raw, 284 * j), (*row, 0))
                    rule.step(17 + j, row)
                self.assertEqual(rule.state, state)
                self.assertEqual({c: v for c, v in enumerate(rule.shift) if v}, shifts)

    def test_lite_fixed_replay(self):
        path = EXAMPLES / "distant-replay-a4lite.log.gz"
        trials = list(starts_from_log(path, expected="distant-replay"))
        self.assertEqual([len(fs) for _, fs in trials], [14] * 8)
        start, frames = trials[0]
        self.assertEqual(start.decision, 25)
        self.assertEqual([f.scan for f in frames if f.point], [17, 18, 27, 28, 29])
        self.assertFalse(any(f.home for f in frames))
        self.assertEqual(min(f.polls for _, fs in trials for f in fs), 13924)

    def test_lite_idle_through_expiry(self):
        path = EXAMPLES / "distant-idle-a4lite.log.gz"
        segments = list(starts_from_log(path, expected="distant-idle"))
        self.assertEqual([len(fs) for _, fs in segments], [32, 1025] * 2)
        for start, frames in segments:
            self.assertFalse(any(f.point or f.home for f in frames))
            self.assertFalse(any(start.rule.shift))
        for start, frames in segments[1::2]:
            self.assertEqual(start.decision, 1041)
            self.assertEqual(start.rule.state, CLOSED)
            self.assertEqual(min(f.polls for f in frames), 17912)
        idle = [f for _, frames in segments[1::2] for f in frames]
        self.assertEqual(max(f.screen_peak for f in idle), 42)
        self.assertEqual(max(f.samples[-1] for f in idle), 37)

    def test_reader_timing_and_independent_decision(self):
        first = reading(17, distant_probe.grid(contact=(0,)), 0)
        port = BytesIO((header("d") + "\n" + first + "\n").encode())
        start = held.Start(run.read_grid_reply(port).decode().strip(), tag="d")
        f = start.frame(run.read_grid_reply(port).decode().strip())
        self.assertEqual((f.point, f.polls, start.rule.state), ((32, 864), 16384, 0))
        for old, new, error in (("17 18", "17 17", "timing"),
                                ("0000c000", "00010000", "timing"),
                                ("0000012c 0000c000", "ffff012c 0000c000", "disagrees")):
            with self.subTest(error=error), self.assertRaisesRegex(ValueError, error):
                held.Start(header("d"), tag="d").frame(first.replace(old, new))

    def test_distant_lift_trace(self):
        start = held.Start(header("d"), tag="d")
        start.frame(reading(17, distant_probe.grid(contact=(0,)), 0))
        row = distant_probe.grid(0, 5, 62, 67, 140)
        for scan in range(18, 23):
            start.frame(reading(scan, row, 22 if scan == 22 else 0))
        self.assertEqual(start.rule.shift[62], 320)
        start.frame(reading(23, row, 22, shifts=start.rule.shift, trace=" + 2 2 003e0140 00430140"))
        self.assertEqual(start.groups, ({62: 320, 67: 320}, {}, False))
        self.assertIsNone(start.frame(reading(24, distant_probe.grid(62, 67), 22, shifts=start.rule.shift)).point)

    def test_follow_up_overflow_is_checked_before_exclusion(self):
        rows = dict(distant_probe.cases())["late overflow"]
        for total in (2, 13):
            start = held.Start(header("t"), tag="t")
            for scan, row in enumerate(rows[:6], 17):
                start.frame(reading(scan, row, 22 if scan == 22 else 0))
            line = reading(23, rows[6], 22, shifts=start.rule.shift,
                           trace=f" + 2 {total} 00080140 00090140")
            if total == 13:
                start.frame(line)
                self.assertTrue(start.groups[-1])
            else:
                with self.assertRaisesRegex(ValueError, "overflow"):
                    start.frame(line)

    def test_wrong_fixture_or_variant(self):
        requests = []
        replies = iter([header("t"), reading(17, distant_probe.grid(), 0)])
        with self.assertRaisesRegex(ValueError, "input mismatch"):
            held.experiment("distant-replay", lambda op: requests.append(op) or next(replies), print)
        self.assertEqual(requests, ["\x0aA", ")"])
        with self.assertRaisesRegex(ValueError, "startup sums"):
            held.Start(header("g"), tag="d")
