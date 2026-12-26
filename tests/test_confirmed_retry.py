"""Experiment 166. Verify deferred reporting, retry limits and the Lite capture."""

import gzip
from io import BytesIO
import unittest

import run
from lab import confirmed_retry as retry, held, reference_window
from lab.baseline import starts
from lab.paths import EXAMPLES
from lab.snapshot_support import Decision


class RetryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = dict(retry.cases())

    def trace(self, name):
        model = retry.Confirmed()
        return [(scan, obs.decision, model.uses) for scan, obs in
                enumerate(retry.observations(self.rows[name], model=model), 17) if obs.decision]

    def test_unconfirmed_attempts_never_reach_the_wire(self):
        self.assertEqual(self.trace("retry"), [(42, Decision.OLDER, 1), (44, Decision.OLDER, 2)])
        self.assertEqual(self.trace("spent"), self.trace("retry"))
        for name, first in (("confirm", 43), ("retry", 45), ("spent", None)):
            out = list(retry.predictions(self.rows[name]))
            for scan, frame in enumerate(out[25:], 42):
                self.assertEqual(bool(frame.report[0]), scan == first)
                self.assertEqual(frame.pulse, first is not None and scan in (first, first + 1))

    def test_age_limit_counts_from_the_original_quiet_grid(self):
        self.assertEqual(self.trace("retry age 32")[-1], (55, Decision.OLDER, 2))
        self.assertEqual(self.trace("retry age 33"), [(42, Decision.OLDER, 1)])
        for age in (32, 33):
            out = list(retry.predictions(self.rows[f"retry age {age}"]))
            self.assertEqual(bool(out[-2].report[0]), age == 32)
        self.assertEqual(self.trace("new quiet run"), [
            (42, Decision.OLDER, 1), (67, Decision.OLDER, 1), (68, Decision.CURRENT, 2)])

    def test_raw_contacts_reset_the_source_and_report_immediately(self):
        for name in ("Home", "ordinary"):
            self.assertEqual(self.trace(name), [(42, Decision.OLDER, 1)])
            frame = list(retry.predictions(self.rows[name]))[26]
            self.assertTrue(frame.pulse)
            self.assertEqual(frame.report[1], name == "Home")
            self.assertEqual(bool(frame.report[0]), name == "ordinary")

    def test_confirmed_pair_keeps_the_second_id_and_pulses_once_on_release(self):
        pending, pair, solo, release, quiet = list(retry.predictions(self.rows["pair"]))[25:30]
        self.assertFalse(pending.pulse)
        self.assertEqual([label for label, _ in pair.report[0]], [1, 2])
        self.assertEqual(solo.report[0], pair.report[0][1:])
        self.assertEqual(release.report, ([], False, False))
        self.assertTrue(release.pulse)
        self.assertFalse(quiet.pulse)

    def test_recorded_returns(self):
        for name, n, first, last, hits in (
            ("margin-lifts-a4", 1, 575, 910, 320),
            ("gentle-center-a4lite", 4, 606, 1008, 403),
            ("slow-pairs-a4lite", 3, 591, 930, 340),
        ):
            with self.subTest(name=name):
                frames = list(starts(name))[2 * n - 1][1]
                rows = [f.samples for f in frames]
                out = list(retry.predictions(rows))
                result = reference_window.coverage(frames, out)
                self.assertEqual((result.first, result.last, result.hits, result.runs), (first, last, hits, 1))
                self.assertTrue(out[last + 1 - 17].pulse)
                self.assertFalse(out[last + 2 - 17].pulse)
                if name == "margin-lifts-a4":
                    trace = retry.observations(rows, model=retry.Confirmed())
                    self.assertEqual([i for i, obs in enumerate(trace, 17) if obs.decision == Decision.OLDER],
                                     [571, 574])
                    self.assertFalse(any(f.pulse for f in out[571 - 17:575 - 17]))
                    self.assertEqual(result.late, 2)

    def test_lite_protocol_and_verified_poll_counts(self):
        with gzip.open(EXAMPLES / "retry-replay-a4lite.log.gz", "rb") as log:
            mode = log.readline().decode().strip()
            port = BytesIO(log.read())
        commands, output = [], []

        def read(op):
            commands.append(op)
            return run.read_grid_reply(port).decode().strip()

        held.experiment(mode, read, output.append)
        self.assertEqual(commands, [op for key in ")*+,-./" for op in ["\x0a" + key] + [")"] * 36])
        self.assertEqual(port.read(), b"end\n")
        self.assertIn("provisional 9 scans, minimum 17023, median 17025 polls", output)
        self.assertIn("other 243 scans, minimum 12510, median 17858 polls", output)
        self.assertEqual([len(fs) for _, fs in starts("retry-replay-a4lite")], [36] * 7)
