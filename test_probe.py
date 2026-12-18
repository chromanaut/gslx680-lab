from io import StringIO
from itertools import groupby
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from images import LINE_READS, PERIOD_READS, live_pages, pages, startup_pages
from run import (capture, changed_channels, compare_registers, handoff, live_scan, snapshots, trace_freshness,
                 trace_startup, trace_sweep, trace_visibility, trace_word_map, verify_setup)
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
                taps = [frames[i] for i in peaks if frames[i][4] and frames[i][4][:3] == [928, 32, 1]]
                self.assertEqual([frame[4][3] for frame in taps], [1, 2, 1, 1])
                self.assertTrue(all(frame[-1].index(frame[5]) == 140 for frame in taps))

    def test_independent_touch_recording(self):
        examples = Path(__file__).with_name("examples")
        idle, peaks = analyze(load(examples / "independent-idle.log.gz"))
        self.assertEqual(len(idle), 128)
        self.assertEqual(peaks, [])
        self.assertEqual(max(f[5] for f in idle), 34)

        rows = load(examples / "independent-touch.log.gz")
        self.assertEqual(len(rows), 1189)
        for i, (_, addr, span, _, contact, tag, samples) in enumerate(rows):
            self.assertEqual(addr, ("5f80", "60c0")[i % 2])
            self.assertIn(span, (2, 3))
            self.assertIsNone(contact)
            self.assertEqual(tag, "I")
            self.assertEqual(samples[150:], (0xaaaa,) * 10)
        frames, peaks = analyze(rows)
        self.assertEqual([frames[i][-1].index(frames[i][5]) for i in peaks],
                         [67, 135, 134, 4, 5, 67, 140, 140])

        # Follow the strongest channel during each swipe, collapsing repeated positions.
        def path(start, end, coordinate):
            positions = (coordinate(delta.index(peak)) for t, *_, peak, tag, delta in frames
                         if start <= t < end and peak >= 180)
            return [pos for pos, _ in groupby(positions)]

        self.assertEqual(path(33, 38, lambda i: i % 10), [0, 5, 1, 6, 2, 7, 3, 8, 4, 9])
        self.assertEqual(path(38, 42, lambda i: i // 10), [*range(13, -1, -1), 14])

    def test_independent_frame_type(self):
        frame = "I 5f80 00000001 00000004 0 " + "0000" * 160
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            read("0 " + frame + " 0000000000000000")
        rows = load(Path(__file__).with_name("examples") / "independent-idle.log.gz")
        with self.assertRaisesRegex(ValueError, "mix"):
            analyze(rows + [read("11 " + frame.replace("I", "F"))])
        for independent, reply in ((False, frame), (True, frame.replace("I", "F")),
                                   (True, frame.replace("5f80", "60c0"))):
            with (self.subTest(reply=reply[:6]), patch("run.command", return_value=reply),
                  patch("sys.stdout", new=StringIO()), self.assertRaisesRegex(RuntimeError, "Unexpected scan")):
                capture(None, StringIO(), 6, independent=independent)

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

    def test_live_pages(self):
        calls = list(range(1, 23)) + [0x4a4c, 0x4bcc]
        table = struct.pack("<B32I", 30, 0x5a5a0f00, *calls, *([0] * 7))
        scan = table + bytes([154]) + bytes(128)
        probe = bytes([0, 42]) + bytes(127)
        for first in (True, False):
            extra = live_pages(scan, probe, first=first)
            self.assertEqual(extra[:5], table[:5])
            self.assertEqual(extra[129:], bytes([155]) + probe[1:])
            words = struct.unpack("<32I", extra[1:129])
            expected = [0x4d80, *calls] if first else [*calls, 0x4d80]
            self.assertEqual(list(words[1:26]), expected)
            self.assertEqual(words[26], 0)
            self.assertEqual(sum(words) % 2**32, sum(struct.unpack("<32I", table[1:])) % 2**32)
        with self.assertRaises(ValueError):
            live_pages(scan, probe[:-1] + b"x", first=True)
        with self.assertRaises(ValueError):
            live_pages(scan[:101] + b"x" + scan[102:], probe, first=False)

    def test_live_recordings(self):
        for position, op, first, step in (("first", "F", 41, 1), ("last", "L", 44, 4)):
            path = Path(__file__).with_name("examples") / f"live-{position}.txt"
            records = path.read_text().splitlines()
            with (patch("run.check", side_effect=[74, 198]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO())):
                self.assertEqual(live_scan(None, position), records)
            self.assertEqual([call.args[1] for call in check.call_args_list], [op, "S"])
            previous = None
            for expected, record in zip(range(first, first + 16 * step, step), records, strict=True):
                frame, index, *values = [int(x, 16) for x in record.split()[1:]]
                self.assertEqual(frame, expected)
                self.assertEqual(index, (frame + 1) % 4)
                slots, samples = values[:4], values[4:]
                self.assertEqual(slots, [0x5f80, 0x60c0] * 2)
                if previous and position == "first":
                    changed = [addr for addr, a, b in zip(slots[:2], previous, samples) if a != b]
                    self.assertEqual(changed, [slots[(index + 3) & 3]])
                previous = samples

    def test_incomplete_live_capture(self):
        sample = "L 00000029" + " 00000000" * 7
        for record in (sample, sample[:-1]):
            with (patch("run.check", return_value=74), patch("run.command", side_effect=[sample, record]),
                  patch("sys.stdout", new=StringIO()), self.assertRaises(RuntimeError)):
                live_scan(None, "first")

    def test_register_comparison(self):
        records = (Path(__file__).with_name("examples") / "registers.txt").read_text().splitlines()
        counts = [0x90000, 0x1b0000, 74, 164, 0x90000, 0x1b0000]
        with (patch("run.check", side_effect=counts) as check, patch("run.command", side_effect=records),
              patch("sys.stdout", new=StringIO()) as output):
            self.assertEqual(compare_registers(None), records)
        self.assertEqual([call.args[1:] for call in check.call_args_list], [
            ("I", "47534c33"), ("S", "47534c33"), ("G", "5a5a5a5a"), ("S", "5a5a5a5a"),
            ("T", "47534c33"), ("S", "47534c33")])
        self.assertIn("FF050040  00000060 -> 0000004b -> 00000060", output.getvalue())
        self.assertIn("FF08007C  ffc00000 -> 00000000 -> ffc00000", output.getvalue())
        initial, live, post = [records[i:i+16] for i in (0, 16, 32)]
        self.assertEqual([row[1:] for row in initial], [row[1:] for row in post])
        for i, row in enumerate(live):
            frame, index, width, total, mapping, variant, mask, mode = [int(x, 16) for x in row.split()[1:]]
            self.assertEqual((frame, index), (41 + i, (2 + i) % 4))
            self.assertEqual((width & 0x1f, total & 0x7ff), (5, 75))
            self.assertEqual((mapping, variant, mask, mode), (0x12345, 0x114, 0, 6))

    def test_invalid_register_capture(self):
        # Reject the previous phase even if the bridge labels stale OEM frames as post-restart.
        for row, message in (("G 00000029", "Invalid snapshot"), ("P 00000029", "sampler heartbeat")):
            with (patch("run.check", return_value=0x90000),
                  patch("run.command", return_value=row + " 00000000" * 7),
                  self.assertRaisesRegex(RuntimeError, message)):
                snapshots(None, "T", "P")
        rows = [f"I {n:04x}0000" + " 00000000" * 7 for n in range(1, 17)]
        with (patch("run.check", side_effect=[0x90000, 0x100000]), patch("run.command", side_effect=rows),
              patch("sys.stdout", new=StringIO()), self.assertRaisesRegex(RuntimeError, "past the capture")):
            snapshots(None, "I", "I")

    def test_setup_recording(self):
        examples = Path(__file__).with_name("examples")
        records = (examples / "setup.txt").read_text().splitlines()
        with (patch("run.check", side_effect=[0x95000, 0x1b0000]) as check,
              patch("run.command", side_effect=records) as command, patch("sys.stdout", new=StringIO())):
            rows = snapshots(None, "U", "U")
            verify_setup(rows)
        self.assertEqual([call.args[1:] for call in check.call_args_list], [("U", "47534c34"), ("S", "47534c34")])
        self.assertEqual([call.args[1] for call in command.call_args_list], ["R"] * 16)

        # Compare the independently written words with the earlier measurements.
        live = (examples / "live-first.txt").read_text().splitlines()
        registers = (examples / "registers.txt").read_text().splitlines()
        sizes = {tuple(row.split()[3:5]) for row in registers if row.startswith("G ")}
        slots = {tuple(row.split()[3:7]) for row in live}
        self.assertEqual({tuple(row.split()[3:5]) for row in rows[1:-1]}, sizes)
        self.assertEqual({tuple(row.split()[5:]) for row in rows[1:-1]}, slots)
        self.assertEqual(rows[0].split()[3:], ["00090006", "00000060"] + ["00004000"] * 4)
        self.assertEqual({row.split()[2] for row in rows}, {"00000000"})

    def test_setup_fields(self):
        # Include nonzero bits outside both masks and four distinct starting addresses.
        original = "a5a50006 80000860 00004000 00004100 00004200 00004300"
        configured = "a5a50005 8000084b 00005f80 000060c0 00005f80 000060c0"
        words = [original] + [configured] * 14 + [original]
        rows = [f"U {i:04x}0000 00000000 {w}" for i, w in enumerate(words, 1)]
        with patch("sys.stdout", new=StringIO()):
            verify_setup(rows)
        for index, field in ((1, 3), (7, 4), (14, 8), (15, 5)):
            with self.subTest(record=index + 1), self.assertRaisesRegex(RuntimeError, "restore|readback"):
                changed = rows.copy()
                parts = changed[index].split()
                parts[field] = f"{int(parts[field], 16) ^ 0x80000000:08x}"
                changed[index] = " ".join(parts)
                verify_setup(changed)
        with self.assertRaisesRegex(RuntimeError, "inconclusive"):
            verify_setup([row.replace(original, configured) for row in rows])
        with self.assertRaisesRegex(RuntimeError, "16 setup"):
            verify_setup(rows[:-1])

    def test_startup_pages(self):
        words = list(range(32))
        scan = struct.pack("<B32I", 55, *words) + bytes([154]) + bytes(128)
        probe = bytes([0, 42]) + bytes(127) + bytes([1, 43]) + bytes(127)
        for entry in (0x4d80, 0x4d88):
            extra = startup_pages(scan, probe, entry=entry)
            self.assertEqual(extra[::129], bytes([55, 155, 156]))
            self.assertEqual(extra[130:258], probe[1:129])
            self.assertEqual(extra[259:], probe[130:])
            patch = list(struct.unpack("<32I", extra[1:129]))
            self.assertEqual([i for i in range(32) if words[i] != patch[i]], [19, 20])
            self.assertEqual(patch[19] >> 22, 0x30800000 >> 22)  # ba,a
            self.assertEqual(0x1bcc + 4 * (patch[19] & 0x3fffff), entry)
            self.assertEqual(sum(patch) % 2**32, sum(words))
        with self.assertRaises(ValueError):
            startup_pages(scan, probe[:-1] + b"x")
        with self.assertRaises(ValueError):
            startup_pages(scan[129:], probe)
        with self.assertRaises(ValueError):
            startup_pages(scan, probe, entry=0x4d81)

    def test_startup_recordings(self):
        for order, op, changes in (("mask-first", "D", 0), ("control-first", "E", 6)):
            path = Path(__file__).with_name("examples") / f"startup-{order}.txt"
            records = path.read_text().splitlines()
            with (patch("run.check", side_effect=[64, 160]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO()) as output):
                self.assertEqual(trace_startup(None, order), records)
            self.assertEqual([call.args[1:] for call in check.call_args_list], [(op, "5a5a5a5a"), ("S", "5a5a5a5a")])
            self.assertIn(f"Observed index changes {changes}", output.getvalue())
            self.assertIn("OEM frame counter advance 0", output.getvalue())
            data = [[int(x, 16) for x in row.split()[2:]] for row in records]
            self.assertEqual(data[:4], [[0] * 5] * 4)
            self.assertTrue(all(row[2] == 0 for row in data[4:12]))
            self.assertEqual(data[11][-2:], [0, 8 if changes else 0])
            self.assertGreater(data[-1][2], 0)
            self.assertEqual(data[-1][-2:], [75, 75])

    def test_invalid_startup(self):
        path = Path(__file__).with_name("examples") / "startup-mask-first.txt"
        rows = path.read_text().splitlines()
        for i, field, value in ((0, 1, "1"), (4, 1, "00000205"), (1, 1, "00000001"),
                                (2, 6, "00000051"), (15, 3, "00000000")):
            parts = rows[i].split()
            parts[field] = value
            with (self.subTest(row=i), patch("run.check", return_value=64),
                  patch("run.command", side_effect=rows[:i] + [" ".join(parts)]), patch("sys.stdout", new=StringIO()),
                  self.assertRaisesRegex(RuntimeError, "startup|change count")):
                trace_startup(None, "mask-first")

    def test_visibility_recordings(self):
        traces = []
        for mode, op, counts in (("nop", "N", [0, 8]), ("asi2", "V", [75, 75])):
            path = Path(__file__).with_name("examples") / f"visibility-{mode}.txt"
            records = path.read_text().splitlines()
            with (patch("run.check", side_effect=[68, 160]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO())):
                self.assertEqual(trace_visibility(None, mode), records)
            self.assertEqual([call.args[1:] for call in check.call_args_list], [(op, "5a5a5a5a"), ("S", "5a5a5a5a")])
            data = [[int(x, 16) for x in row.split()[2:]] for row in records]
            self.assertEqual(data[7], [3, 3, 0, 0, 8])
            self.assertEqual(data[8], [3, 3, 0, *counts])
            self.assertEqual([row[3:] for row in data[8:12]], [counts] * 4)
            self.assertGreater(data[12][2], 0)
            self.assertEqual(data[12][3:], [75, 75])
            traces.append(data)
        # Only the two fill counts differ, and only while interrupts are masked.
        control, store = traces
        self.assertEqual(control[:8], store[:8])
        self.assertEqual(control[12:], store[12:])
        self.assertEqual([r[:3] for r in control], [r[:3] for r in store])

    def test_invalid_visibility(self):
        path = Path(__file__).with_name("examples") / "visibility-asi2.txt"
        rows = path.read_text().splitlines()
        for field, value, reason in ((0, "N", "record"), (1, "00000009", "phase"),
                                     (3, "00000005", "change count"), (4, "00000001", "frame counter")):
            bad = rows.copy()
            parts = bad[8].split()
            parts[field] = value
            bad[8] = " ".join(parts)
            with (self.subTest(field=field), patch("run.check", side_effect=[68, 160]),
                  patch("run.command", side_effect=bad), patch("sys.stdout", new=StringIO()),
                  self.assertRaisesRegex(RuntimeError, reason)):
                trace_visibility(None, "asi2")

    def test_freshness_recordings(self):
        for mode, op, first, sums in (("once", "W", 0, 8), ("each", "X", 15, 15)):
            path = Path(__file__).with_name("examples") / f"freshness-{mode}.txt"
            records = path.read_text().splitlines()
            with (patch("run.check", side_effect=[71, 160]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO()) as output):
                self.assertEqual(trace_freshness(None, mode), records)
            self.assertEqual([call.args[1:] for call in check.call_args_list], [(op, "5a5a5a5a"), ("S", "5a5a5a5a")])
            self.assertIn(f"First word {first} 0", output.getvalue())
            self.assertIn(f"75-word sum {sums} 0", output.getvalue())
            data = [[int(x, 16) for x in row.split()[1:]] for row in records]
            self.assertEqual([row[0] & 255 for row in data], [3, 0, 1, 2] * 4)
            for last, current in zip(data, data[1:]):
                changed = [i for i in range(2, 6) if last[i] != current[i]]
                if current[0] & 1:  # A selected
                    self.assertEqual(changed, [2, 4] if mode == "each" else [])
                else:  # B selected
                    self.assertEqual(changed, [3, 5] if mode == "each" else [5])

    def test_invalid_freshness(self):
        path = Path(__file__).with_name("examples") / "freshness-each.txt"
        rows = path.read_text().splitlines()
        for field, value, reason in ((0, "W", "startup record"), (1, "00030000", "Invalid record"),
                                     (1, "00020001", "changed during read"), (1, "00020101", "Nonconsecutive"),
                                     (1, "00020404", "Invalid record"), (2, "00000001", "frame counter")):
            parts = rows[1].split()
            parts[field] = value
            with (self.subTest(value=value), patch("run.check", return_value=71),
                  patch("run.command", side_effect=[rows[0], " ".join(parts)]), patch("sys.stdout", new=StringIO()),
                  self.assertRaisesRegex(RuntimeError, reason)):
                trace_freshness(None, "each")
        with (patch("run.check", side_effect=[71, 71]), patch("run.command", side_effect=rows),
              patch("sys.stdout", new=StringIO()), self.assertRaisesRegex(RuntimeError, "stalled")):
            trace_freshness(None, "each")

    def test_word_map_recordings(self):
        for mode, op in (("once", "Y"), ("each", "Z")):
            path = Path(__file__).with_name("examples") / f"word-map-{mode}.txt"
            records = path.read_text().splitlines()
            with (patch("run.check", side_effect=[71, 160]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO()) as output):
                self.assertEqual(trace_word_map(None, mode), records)
            self.assertEqual([call.args[1:] for call in check.call_args_list], [(op, "5a5a5a5a"), ("S", "5a5a5a5a")])
            lines = output.getvalue().splitlines()[1:]
            self.assertEqual(len(lines), 12)
            for step, selected in enumerate("BABA"):
                index = step % 4
                self.assertEqual(lines[3 * step], f"Index {(index - 1) % 4} -> {index} selects {selected}")
                for bank, line in zip("AB", lines[3 * step + 1:3 * step + 3]):
                    label, count, marks = line.split()
                    self.assertEqual(label, bank)
                    self.assertEqual(len(marks), 75)
                    self.assertEqual(int(count), marks.count("#"))
                    if bank != selected or (mode == "once" and bank == "A"):
                        self.assertEqual(marks, "." * 75)
                    elif mode == "once":
                        self.assertEqual(marks, "." * 16 + "#" * 8 + "." * 51)
                    else:
                        self.assertTrue(marks.startswith("#" * 71))
                        self.assertEqual(int(count), (74, 73, 73, 72)[step])

    def test_invalid_word_map(self):
        path = Path(__file__).with_name("examples") / "word-map-each.txt"
        rows = path.read_text().splitlines()
        parts = rows[1].split()
        for field, value, reason in ((0, "Y", "startup record"), (1, "00020001", "changed during read"),
                                     (1, "00020101", "Nonconsecutive"), (2, "00000001", "frame counter"),
                                     (5, "00000000", "checksum"), (154, "00000000", "checksum"),
                                     (154, "", "startup record")):
            bad = parts.copy()
            bad[field] = value
            with (self.subTest(field=field, value=value), patch("run.check", return_value=71),
                  patch("run.command", side_effect=[rows[0], " ".join(bad).strip()]),
                  patch("sys.stdout", new=StringIO()), self.assertRaisesRegex(RuntimeError, reason)):
                trace_word_map(None, "each")
        with (patch("run.check", side_effect=[71, 71]), patch("run.command", side_effect=rows),
              patch("sys.stdout", new=StringIO()), self.assertRaisesRegex(RuntimeError, "stalled")):
            trace_word_map(None, "each")

    def test_counter_read_recordings(self):
        for mode, op, start in (("frame", "1", 16), ("skip", "2", None), ("shift", "3", 24)):
            path = Path(__file__).with_name("examples") / f"counter-{mode}.txt"
            records = path.read_text().splitlines()
            with (self.subTest(mode=mode), patch("run.check", side_effect=[74, 290]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO()) as output):
                self.assertEqual(trace_word_map(None, mode), records)
                self.assertEqual([c.args[1] for c in check.call_args_list], [op, "S"])
                maps = [line.split() for line in output.getvalue().splitlines() if line.startswith(("A ", "B "))]
                fixed = "." * 75
                if start is None:
                    first, second = "#" + "." * 74, fixed
                else:
                    first = second = "." * start + "#" * 8 + "." * (67 - start)
                expected = [fixed, first, fixed, fixed, fixed, second, fixed, fixed]
                self.assertEqual(maps, [[bank, str(row.count("#")), row] for bank, row in zip("AB" * 4, expected)])

    def test_counter_read_boundaries(self):
        path = Path(__file__).with_name("examples") / "counter-skip.txt"
        rows = path.read_text().splitlines()
        for i, value, reason in ((0, "00000001", "frame counter"), (1, "00000000", "sentinel"),
                                 (3, "00000001", "sentinel"), (4, "ffffffff", "frame counter")):
            bad = rows.copy()
            fields = bad[i].split()
            fields[2] = value
            bad[i] = " ".join(fields)
            with (self.subTest(row=i), patch("run.check", return_value=74), patch("run.command", side_effect=bad),
                  patch("sys.stdout", new=StringIO()), self.assertRaisesRegex(RuntimeError, reason)):
                trace_word_map(None, "skip")

    def check_sweep(self, filename, reads, expected):
        """Replay both orders. Each expected address has a first changed word per buffer or None."""
        rows = (Path(__file__).with_name("examples") / filename).read_text().splitlines()
        self.assertEqual(len(rows), 5 * len(expected))
        groups = [rows[i:i+5] for i in range(0, len(rows), 5)]
        for order in ("forward", "reverse"):
            cases = expected if order == "forward" else expected[::-1]
            records = rows if order == "forward" else [row for group in reversed(groups) for row in group]
            with (self.subTest(order=order), patch("run.check", side_effect=[74, 290] * len(cases)) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO()) as output):
                self.assertEqual(trace_sweep(None, order, reads), records)
                commands = [op for tag, *_ in cases for op in (tag, "S")]
                self.assertEqual([c.args[1] for c in check.call_args_list], commands)
                summary = output.getvalue().splitlines()[-4 * len(cases):]
                for i, (_, addr, start_a, start_b) in enumerate(cases):
                    for step, (before, after) in enumerate(((3, 0), (0, 1), (1, 2), (2, 3))):
                        a, b = "-", "-"
                        if after % 2 == 1 and start_a is not None:
                            a = ",".join(str(n) for n in range(start_a, start_a + 8))
                        if after % 2 == 0 and start_b is not None:
                            b = ",".join(str(n) for n in range(start_b, start_b + 8))
                        self.assertEqual(summary[4*i + step].split(),
                                         [f"{addr:04x}", str(before), "->", str(after), a, b])

    def test_line_sweep(self):
        expected = [(tag, 0x4fc + 4*i, None, {"a": 8, "j": 24}.get(tag, 16))
                    for i, tag in enumerate("abcdefghij")]
        self.check_sweep("line-sweep.txt", LINE_READS, expected)

    def test_period_sweep(self):
        pattern = [(32, None), (None, 16), (None, None), (None, None)]
        expected = [(tag, 0x100*i, *pattern[i % 4]) for i, tag in enumerate("klmnopqrstuvwxyz")]
        self.check_sweep("period-sweep.txt", PERIOD_READS, expected)

    def test_line_sweep_rejects_repeated_address(self):
        rows = (Path(__file__).with_name("examples") / "line-sweep.txt").read_text().splitlines()
        with (patch("run.check", side_effect=[74, 290, 74]), patch("run.command", side_effect=rows[:5] + rows[:1]),
              patch("sys.stdout", new=StringIO()), self.assertRaisesRegex(RuntimeError, "startup record")):
            trace_sweep(None, "forward", LINE_READS)

    def test_changed_channels(self):
        self.assertEqual(changed_channels({0: 0x12340000, 1: 0x00010001}), 3)
        self.assertEqual(changed_channels({70: 1}), 1)
        self.assertEqual(changed_channels({70: 0xffff0000, 71: 1, 74: 0xffffffff}), 0)

    def test_eviction_recordings(self):
        for mode, op, counts in (("control", "4", [0, 0, 0, 0]), ("lines", "5", [74, 73, 72, 71]),
                                 ("repeat", "6", [74, 73, 73, 73])):
            path = Path(__file__).with_name("examples") / f"eviction-{mode}.txt"
            records = path.read_text().splitlines()
            with (self.subTest(mode=mode), patch("run.check", side_effect=[74, 290]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO()) as output):
                self.assertEqual(trace_word_map(None, mode), records)
                self.assertEqual([c.args[1] for c in check.call_args_list], [op, "S"])
                first, _, *lines = output.getvalue().splitlines()
                self.assertTrue(first.endswith("A 75  B 75"))
                self.assertEqual(len(lines), 20)
                for step, selected in enumerate("BABA"):
                    index, a, b, blocks, channels = lines[5*step:5*step + 5]
                    self.assertTrue(index.endswith(f"selects {selected}"))
                    count = counts[step]
                    active = int(selected == "B")
                    self.assertEqual(int((a, b)[active].split()[1]), count)
                    self.assertEqual((a, b)[1-active].split()[2], "." * 75)
                    expected = [0, 0]
                    if count:
                        expected[active] = 9 if count == 71 else 10
                    self.assertTrue(blocks.endswith(f"A {expected[0]}  B {expected[1]}"))
                    expected[active] = 141 if count else 0
                    self.assertTrue(channels.endswith(f"A {expected[0]}  B {expected[1]}"))

    def test_initial_store_recordings(self):
        for mode, op in (("control", "4"), ("lines", "5"), ("fixed-only", "7"), ("lines-only", "8")):
            path = Path(__file__).with_name("examples") / f"initial-{mode}.txt"
            records = path.read_text().splitlines()
            with (self.subTest(mode=mode), patch("run.check", side_effect=[74, 290]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO()) as output):
                self.assertEqual(trace_word_map(None, mode), records)
                self.assertEqual([c.args[1] for c in check.call_args_list], [op, "S"])
                lines = output.getvalue().splitlines()
                self.assertTrue(lines[0].endswith("A 75  B 75"))
                channels = [line.split()[-4:] for line in lines if line.startswith("Changed channels")]
                if mode in ("lines", "lines-only"):
                    expected = [["A", "0", "B", "141"], ["A", "141", "B", "0"]] * 2
                else:
                    expected = [["A", "0", "B", "0"]] * 4
                self.assertEqual(channels, expected)

    def test_initial_fill_counts(self):
        path = Path(__file__).with_name("examples") / "initial-fixed-only.txt"
        records = path.read_text().splitlines()
        fields = records[0].split()
        # Simulate one word still holding the startup fill, with a matching sum.
        fields[3] = f"{(int(fields[3], 16) - int(fields[5], 16) + 0xaaaaaaaa) & 0xffffffff:08x}"
        fields[5] = "aaaaaaaa"
        records[0] = " ".join(fields)
        with (patch("run.check", side_effect=[74, 290]), patch("run.command", side_effect=records),
              patch("sys.stdout", new=StringIO()) as output):
            trace_word_map(None, "fixed-only")
            self.assertTrue(output.getvalue().splitlines()[0].endswith("A 74  B 75"))

    def test_independent_recordings(self):
        for mode, tag, filled in (("idle", "0", (0, 0)), ("basic", "-", (32, 0)),
                                  ("mask", "K", (75, 75)), ("start", "9", (75, 75))):
            path = Path(__file__).with_name("examples") / f"independent-{mode}.txt"
            records = path.read_text().splitlines()
            with (self.subTest(mode=mode), patch("run.check", side_effect=[74, 290]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO()) as output):
                self.assertEqual(trace_word_map(None, mode), records)
                self.assertEqual([c.args[1:] for c in check.call_args_list],
                                 [(tag, "47534c35"), ("S", "47534c35")])
                lines = output.getvalue().splitlines()
                self.assertEqual(len(records), 5)
                self.assertEqual(sum("timeout" in line for line in lines), 5 if mode == "idle" else 0)
                for i, row in enumerate(records):
                    index = 0 if mode == "idle" else (i + 3) % 4
                    self.assertIn(f"index {index} ", lines[i])
                    self.assertTrue(lines[i].endswith(f"A {filled[0]}  B {filled[1]}"))
                    words = [int(x, 16) for x in row.split()[5:]]
                    if mode != "start":
                        for bank, count in zip((words[:75], words[75:]), filled):
                            self.assertEqual(bank, [0x1ffe1ffe] * count + [0xaaaaaaaa] * (75 - count))
                if mode == "start":
                    self.assertEqual(lines[-1], "." * 40 + "#" * 70 + "." * 40)
                    changes = [line.split()[-4:] for line in lines if line.startswith("Changed channels")]
                    self.assertEqual(changes, [["A", "0", "B", "70"], ["A", "70", "B", "0"],
                                               ["A", "0", "B", "67"], ["A", "64", "B", "0"]])
                else:
                    self.assertEqual(lines[-1], "." * 150)

    def test_independent_sequence_recordings(self):
        # Positions in the five recorded runs, including the unidentified tail.
        for mode, tag, start, stop, tail in (
            ("seq0", ":", 40, 110, 0),
            ("seq7", "=", 0, 110, 0),
            ("seq14", "_", 0, 140, 0),
            ("seq15", "~", 0, 141, 5),
            ("seq16", "@", 0, 141, 5),
        ):
            path = Path(__file__).with_name("examples") / f"independent-{mode}.txt"
            records = path.read_text().splitlines()
            with (self.subTest(mode=mode), patch("run.check", side_effect=[74, 290]) as check,
                  patch("run.command", side_effect=records), patch("sys.stdout", new=StringIO()) as output):
                self.assertEqual(trace_word_map(None, mode), records)
                self.assertEqual([c.args[1:] for c in check.call_args_list],
                                 [(tag, "47534c35"), ("S", "47534c35")])
                lines = output.getvalue().splitlines()
                self.assertEqual(len(records), 5)
                for line, index in zip(lines[:5], (3, 0, 1, 2, 3)):
                    self.assertIn(f"index {index}  change after", line)
                    self.assertTrue(line.endswith("A 75  B 75"))
                changes = [line.split()[-4:] for line in lines if line.startswith("Changed channels")]
                self.assertEqual(len(changes), 4)
                for i, (_, a, _, b) in enumerate(changes):
                    selected, other = (a, b) if i % 2 else (b, a)
                    self.assertGreater(int(selected), 0)
                    self.assertEqual(int(other), 0)
                self.assertEqual(lines[-3], f"Varying positions 0-139  {min(stop, 140) - start}/140"
                                 f"  position 140  {int(stop > 140)}/1  positions 141-149  {tail}/9")
                self.assertEqual(lines[-2], f"Varying channels across both buffers ({stop - start + tail})")
                self.assertEqual(lines[-1], "." * start + "#" * (stop - start) + "." * (150 - stop - tail) + "#" * tail)

    def test_independent_rejects_invalid_poll_records(self):
        path = Path(__file__).with_name("examples") / "independent-start.txt"
        rows = path.read_text().splitlines()
        for field, value, error in ((2, "00010001", "poll budget"), (2, "00000000", "timeout"),
                                    (1, "00020101", "Nonconsecutive"), (1, "00020001", "changed during read"),
                                    (3, "00000000", "checksum")):
            fields = rows[1].split()
            fields[field] = value
            with (self.subTest(value=value), patch("run.check", return_value=74),
                  patch("run.command", side_effect=[rows[0], " ".join(fields)]),
                  patch("sys.stdout", new=StringIO()), self.assertRaisesRegex(RuntimeError, error)):
                trace_word_map(None, "start")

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
        self.assertEqual(frames[9][4], [928, 32, 1, 1])
        self.assertEqual(frames[10][4], [])
        self.assertEqual(frames[9][-1][140], 1800)
        self.assertEqual(frames[8][-1][140], 800)
        self.assertEqual(frames[9][-1][150:], [0] * 10)


if __name__ == "__main__":
    unittest.main()
