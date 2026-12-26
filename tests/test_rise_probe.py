import gzip
from io import BytesIO
import struct
import unittest

import run
from lab import confirmed_retry, distant_probe, held, margin_probe, rise_probe, secondary_probe, single_probe, snapshot_probe
from lab.baseline import starts_from_log
from lab.paths import EXAMPLES
from lab.single_recovery import Single
from tools.images import fixed_blocks


LOG = EXAMPLES / "rise-replay-a4lite.log.gz"


class RiseProbeTests(unittest.TestCase):
    def test_shared_payloads_reconstruct_all_banks(self):
        chunks, pieces, index = fixed_blocks()
        self.assertEqual(len(index), 48 * 32 * 4)
        self.assertEqual(len(chunks) % 16, 0)
        self.assertEqual(len(pieces) % 8, 0)
        data = b"".join(chunks[16 * i:16 * i + 16] for i, in struct.iter_unpack("<H", pieces))
        self.assertEqual(len(data), len(pieces) * 8)
        blocks = iter(struct.iter_unpack("<H", index))
        for cases in (distant_probe.cases, single_probe.cases, rise_probe.additional,
                      secondary_probe.timing_cases, margin_probe.timing_cases, snapshot_probe.distinct_bank,
                      confirmed_retry.timing_banks):
            for _, payload in struct.iter_unpack("<B128s", distant_probe.input_pages(cases)):
                lo, hi = next(blocks)[0], next(blocks)[0]
                self.assertEqual(data[64 * lo:64 * lo + 64] + data[64 * hi:64 * hi + 64], payload)
        self.assertIsNone(next(blocks, None))

    def test_peak_threshold_on_every_cell(self):
        for channel in range(140):
            with self.subTest(channel=channel):
                rule = Single(tuple(range(141)), 16)
                extra = []
                for scan, row in enumerate(rise_probe.peak_boundary(channel), 17):
                    result = rule.report(scan, row)
                    if result.screen and not result.ordinary:
                        extra.append(scan)
                self.assertEqual(extra, [26, 27])

    def test_lite_replay(self):
        trials = list(starts_from_log(LOG, expected="rise-replay"))
        self.assertEqual([len(fs) for _, fs in trials], [14] * 9 + [1025] + [14] * 6)
        self.assertEqual(trials[9][0].decision, 1041)
        self.assertEqual(trials[-1][0].groups, ({62: 320, 67: 320}, {}, False))
        self.assertEqual(trials[3][1][-4].point, (32, 864))
        self.assertEqual([f.point for f in trials[0][1][-4:]],
                         [(315, 510), (316, 510), (317, 509), None])
        visible = ([24, 25], [26], [25], [25, 26], [25, 26], [23])
        for (_, frames), expected in zip(trials[10:], visible, strict=True):
            self.assertEqual([f.scan for f in frames if f.scan >= 23 and isinstance(f.point, tuple)], expected)
        for _, frames in trials[13:15]:
            self.assertEqual([f.scan for f in frames if f.home], [23, 25, 26])

    def test_wire_selection_and_missing_retap(self):
        with gzip.open(LOG, "rb") as log:
            mode = log.readline().decode().strip()
            port = BytesIO(log.read())
        selections = []

        def read(command):
            if command != ")":
                selections.append(command)
            return run.read_grid_reply(port).decode().strip()

        held.experiment(mode, read, lambda _: None)
        self.assertEqual(selections, ["\x0a" + c for c in "klmnopqrstuvwxyz"])
        self.assertEqual(port.read(), b"end\n")

        # An otherwise valid ordinary-only trace must fail at the restored onset.
        with gzip.open(EXAMPLES / "single-replay-a4lite.log.gz", "rt") as log:
            next(log)
            start = held.Start("v" + next(log).strip()[1:], tag="v")
            for _ in range(10):
                start.frame(next(log).strip())
            with self.assertRaisesRegex(ValueError, "report disagrees at scan 27"):
                start.frame(next(log).strip())
