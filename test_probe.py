from io import StringIO
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from images import pages
from run import handoff
from view import analyze, load, read


class ProbeTests(unittest.TestCase):
    def test_unknown_table(self):
        with self.assertRaises(ValueError):
            pages(struct.pack("<III", 0xf0, 2, 0) + bytes(4587 * 8))

    def test_recorded_gestures(self):
        examples = Path(__file__).with_name("examples")
        for name, count, events in (("sweeps", 1923, 8), ("bezel", 1609, 10)):
            rows = load(examples / f"{name}.log.gz")
            self.assertEqual(len(rows), count)
            self.assertTrue(all(row[-1][150:] == (0xaaaa,) * 10 for row in rows))
            frames, peaks = analyze(rows)
            self.assertEqual(len(peaks), events)
            if name == "bezel":
                taps = [frames[i] for i in peaks if frames[i][4] == [928, 32, 1]]
                self.assertEqual(len(taps), 4)
                self.assertTrue(all(frame[-1].index(frame[5]) == 140 for frame in taps))

    def replay_handoff(self, records):
        status = "S b4820000 47534c32 00000001 00000000 00000000 01000000"
        log = StringIO()
        with (patch("run.command", side_effect=[status, *records]) as command,
              patch("run.time.sleep"), patch("sys.stdout", new=StringIO())):
            handoff(None, log)
        self.assertEqual([call.args[1] for call in command.call_args_list], ["H"] + ["M"] * 24)
        return [line.split(" ", 1)[1] for line in log.getvalue().splitlines()]

    def test_recorded_handoffs(self):
        for number, words in ((1, ["10131059", "101d1066"]), (2, ["1023106b", "10281071"])):
            with self.subTest(run=number):
                path = Path(__file__).with_name("examples") / f"handoff-{number}.txt"
                records = [line.split(" ", 1)[1] for line in path.read_text().splitlines()]
                self.assertEqual(self.replay_handoff(records), records)
                # In these captures the monitor ran while the scan index stayed at zero.
                for record in records:
                    fields = record.split()
                    self.assertEqual(fields[3], "00000000")  # index changes
                    self.assertEqual(fields[4:8], ["00004000"] * 4)
                    self.assertEqual(fields[8], "00000000")  # current index
                    self.assertEqual(fields[9:], words)

    def test_invalid_handoff(self):
        sample = "M 47534c32 00000001" + " 00000000" * 8
        with self.assertRaisesRegex(RuntimeError, "heartbeat stalled"):
            self.replay_handoff([sample, sample])
        with self.assertRaisesRegex(RuntimeError, "Invalid monitor record"):
            self.replay_handoff([sample[:-1]])
        with self.assertRaisesRegex(RuntimeError, "Invalid monitor record"):
            self.replay_handoff([sample.replace("47534c32", "47534c31")])

    def test_bezel(self):
        def row(t, addr, peak=0, report=""):
            values = [4100 if addr == "5f80" else 4400] * 150 + [0xaaaa] * 10
            values[140] += peak
            raw = struct.pack("<160H", *values).hex()
            return read(f"{t} F {addr} fffffffa 00000009 0 {raw} {report}")

        rows = [row(t, a) for t in range(4) for a in ("5f80", "60c0")]
        rows += [row(6, "60c0", 800), row(6.1, "5f80", 1800, "0100042b2010a003"),
                 row(7, "60c0", 0, "0000000000000000"), row(8, "5f80", 500)]
        frames, peaks = analyze(rows)
        self.assertEqual(peaks, [9, 11])
        self.assertEqual(frames[9][2], 15)
        self.assertIsNone(frames[8][4])
        self.assertEqual(frames[9][4], [928, 32, 1])
        self.assertEqual(frames[10][4], [])
        self.assertEqual(frames[9][-1][140], 1800)
        self.assertEqual(frames[8][-1][140], 800)
        self.assertEqual(frames[9][-1][150:], [0] * 10)


if __name__ == "__main__":
    unittest.main()
