from contextlib import redirect_stdout
import gzip
from io import StringIO
import unittest
from unittest.mock import Mock, patch

import run
from lab import candidate_live as live
from lab.paths import EXAMPLES


def rows(mode, device="a4lite"):
    with gzip.open(EXAMPLES / f"candidate-{mode}-{device}.log.gz", "rt", encoding="ascii") as log:
        return log.read().splitlines()


class CandidateLiveTests(unittest.TestCase):
    def test_recordings_and_cues(self):
        cases = (("a4lite", "idle", 0), ("a4lite", "touch", 832), ("a4", "idle", 0), ("a4", "touch", 785))
        for device, mode, pulses in cases:
            data = rows(mode, device)
            self.assertIn(f"1512 scans, {pulses} pulses, 0 cancellations", live.verify(data))
            port, log, prompts = Mock(), StringIO(), StringIO()
            port.readline.side_effect = [(line + "\n").encode() for line in data[1:]]
            with redirect_stdout(prompts):
                run.capture_candidate(port, log, mode)
            port.write.assert_called_once_with(b"\0")
            self.assertEqual(log.getvalue().splitlines(), data)
            cues = list(live.CUES.values()) if mode == "touch" else []
            self.assertEqual(prompts.getvalue().splitlines(), ["Action: " + cue for cue in cues])

    def test_wrong_program_or_stale_heartbeat(self):
        for index, old, new in ((2, "47534c60", "47534c50"), (2, " 17", " 18"), (-2, " 1529", " 1528")):
            data = rows("idle")
            data[index] = data[index].replace(old, new)
            with self.assertRaisesRegex(ValueError, "heartbeat"):
                live.verify(data)

    def test_gap_or_torn_report(self):
        data = rows("idle")
        with self.assertRaisesRegex(ValueError, "incomplete"):
            live.verify(data[:-3] + data[-2:])
        data[4] = data[3]
        with self.assertRaisesRegex(ValueError, "slot"):
            live.verify(data)
        data[3] = data[3].replace("00118000", "00000000", 1)
        with self.assertRaisesRegex(ValueError, "header"):
            live.verify(data)

    def test_missing_release_or_extra_pulse(self):
        for device, screen, home in (("a4lite", 944, 1416), ("a4", 938, 1414)):
            for scan in (screen, home, home + 1):
                with self.subTest(device=device, scan=scan):
                    data = rows("touch", device)
                    index = 3 + scan - 17
                    fields = data[index].split()
                    fields[2:4] = ["1", "2"] if scan > home else ["0", "0"]
                    data[index] = " ".join(fields)
                    with self.assertRaisesRegex(ValueError, "pulse"):
                        live.verify(data)

    def test_quiet_or_incorrectly_timed_gestures(self):
        with self.assertRaisesRegex(ValueError, "sequence"):
            live.verify(["touch", *rows("idle")[1:]])
        with self.assertRaisesRegex(ValueError, "activity"):
            live.verify(["idle", *rows("touch")[1:]])
        early = dict(zip((108, 200, 610, 810, 1020, 1300), live.CUES.values(), strict=True))
        with patch.object(live, "CUES", early), self.assertRaisesRegex(ValueError, "cue interval"):
            live.verify(rows("touch"))
