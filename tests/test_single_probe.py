from io import BytesIO
import gzip
import struct
import unittest

import run
from lab import distant_probe, held, single_probe
from lab.baseline import starts_from_log
from lab.paths import EXAMPLES
from lab.recovery import CLOSED
from lab.single_recovery import Single


LOG = EXAMPLES / "single-replay-a4lite.log.gz"


class SingleProbeTests(unittest.TestCase):
    def test_page_layout(self):
        data = distant_probe.input_pages(single_probe.cases)
        self.assertEqual(len(data), 10 * 32 * 129)
        for index, (name, rows) in enumerate(single_probe.cases()):
            with self.subTest(name=name):
                bank = data[index * 32 * 129:(index + 1) * 32 * 129]
                self.assertEqual(bank[::129], bytes(range(32, 64)))
                raw = b"".join(page for _, page in struct.iter_unpack("<B128s", bank))
                for j, row in enumerate(rows):
                    self.assertEqual(struct.unpack_from("<142h", raw, 284 * j), (*row, 0))

    def test_lite_decisions(self):
        trials = list(starts_from_log(LOG, expected="single-replay"))
        self.assertEqual([len(fs) for _, fs in trials], [14] * 9 + [1025])
        self.assertEqual([s.rule.state for s, _ in trials],
                         [25, 27, 21, 22, 0, CLOSED, 22, 22, 22, CLOSED])
        self.assertEqual(trials[-1][0].decision, 1041)
        self.assertEqual(min(f.polls for _, fs in trials for f in fs), 13982)
        self.assertEqual(trials[1][0].groups, ({62: 320, 67: 320}, {72: 320}, False))
        self.assertEqual(trials[6][0].groups, ({0: 320, 1: 320}, {}, True))
        self.assertEqual(trials[7][0].groups, ({62: 320, 67: 320}, {}, False))
        ordinary, paused = trials[2], trials[3]
        self.assertEqual(ordinary[1][-4].point, (320, 480))
        self.assertEqual(paused[1][-4].point, (32, 864))
        self.assertTrue(ordinary[1][-2].home)
        self.assertFalse(paused[1][-2].home)

    def test_extra_reports_remain_suppressed(self):
        start, frames = next(starts_from_log(LOG))
        rule = Single(start.channels, 16)
        extras = []
        for f in frames:
            report = rule.report(f.scan, f.samples)
            if report.screen and not report.ordinary:
                extras.append(f.scan)
        self.assertEqual(extras, [27, 28, 29])
        self.assertEqual([f.scan for f in frames if f.point], [17, 18])

    def test_wire_commands_and_header(self):
        with gzip.open(LOG, "rb") as log:
            mode = log.readline().decode().strip()
            port = BytesIO(log.read())
        selections = []

        def read(command):
            if command != ")":
                selections.append(command)
            return run.read_grid_reply(port).decode().strip()

        held.experiment(mode, read, lambda _: None)
        self.assertEqual(selections, ["\x0a" + c for c in "abcdefghij"])
        self.assertEqual(port.read(), b"end\n")
