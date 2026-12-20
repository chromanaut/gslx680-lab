from contextlib import redirect_stdout
from io import BytesIO, StringIO
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from lab import drift
from lab.paths import EXAMPLES
from run import capture_drift, read_drift_reply


def pack(words):
    words[1] = (words[0] + sum(words[2:])) & 0xffffffff
    return struct.pack("<796I", *words).hex()


def block(end, updates=None, *, separate=False):
    """Synthetic scan samples, keyed by scan and raw channel."""
    words = [end, 0] + [0] * 282
    for scan in range(end - 63, end + 1):
        index = scan % 4
        bank = 0 if index % 2 else 1
        samples = (updates or {}).get(scan, {})
        mask = 0
        peak = channel = 0
        for i, value in samples.items():
            slot = 2 + bank * 141 + i
            words[slot] = max(words[slot], value)
            if value >= 180:
                mask |= 1 << i
            if i < 140 and value > peak:
                peak, channel = value, i
        bezel = samples.get(140, 0)
        if separate:
            point = (0x80000000 if bezel >= 180 else 0) | (0x014001c0 if peak >= 180 else 0)
        else:
            point = 0 if not mask else (0xffffffff if bezel >= peak else 0x014001c0)
        words.extend([point, (channel << 16) + peak, ((bezel & 65535) << 16) + index])
        words.extend((mask >> i) & 0xffffffff for i in range(0, 141, 32))
    return f"/ {end * 18500} {end} {pack(words)}"


class DriftTests(unittest.TestCase):
    def test_buffer_thresholds_and_continuity(self):
        run = drift.Run(86)
        frames = run.add(block(128, {65: {0: 179, 140: -20}, 66: {0: 180, 140: 180},
                                     67: {0: 181}, 127: {31: 180, 32: 181, 139: 200}}))
        self.assertEqual(frames[0].bezel, -20)
        self.assertIsNone(frames[1].point)
        self.assertTrue(frames[1].home)
        self.assertEqual(run.maximum[0][0], 181)
        self.assertEqual(run.maximum[1][0], 180)
        self.assertEqual(run.maximum[0][140], 0)
        self.assertEqual(run.maximum[1][140], 180)
        run.add(block(192, {129: {31: 190, 32: 180}, 133: {31: 201}}))
        self.assertEqual((run.screen, run.bezel), (4, 1))
        self.assertEqual(run.samples[0][31], 3)
        self.assertEqual(run.crossings[0][31], 2)
        self.assertEqual(run.crossings[0][32], 1)
        self.assertEqual(run.first_crossing, [67, 66])
        self.assertEqual(list(drift.bits(frames[-2].mask)), [31, 32, 139])
        run.finish(220)

    def test_independent_reports(self):
        samples = {65: {140: 180}, 66: {140: 500, 72: 180}, 67: {140: 180, 72: 180},
                   68: {140: 180, 72: 500}, 69: {140: 179, 72: 180}}
        run = drift.Run(86, separate=True)
        frames = run.add(block(128, samples, separate=True))
        self.assertEqual([f.kind for f in frames[:6]], ["bezel", "both", "both", "both", "screen", "clear"])
        self.assertEqual([f.point for f in frames[:6]], [None] + [(320, 448)] * 4 + [None])
        self.assertEqual((run.screen, run.bezel, run.both), (4, 4, 3))

    def test_independent_report_must_agree_with_both_signals(self):
        record = block(128, {65: {140: 180, 72: 300}}, separate=True)
        prefix, body = record.rsplit(" ", 1)
        for wrong in (0, 0x80000000, 0x014001c0, 0xffffffff, 0x80010001, 0x80200020):
            words = list(struct.unpack("<796I", bytes.fromhex(body)))
            words[284] = wrong
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                drift.decode(prefix + " " + pack(words), 128, separate=True)
        with self.assertRaises(ValueError):
            drift.decode(record, 128)

    def test_independent_capture(self):
        log = StringIO()
        replies = [block(n, separate=True) for n in range(128, 513, 64)]
        with (patch("run.check", side_effect=[86, 545]) as check,
              patch("run.command", side_effect=replies), redirect_stdout(StringIO())):
            capture_drift(None, log, 6, separate=True)
        self.assertEqual([c.args[1:] for c in check.call_args_list], [("J", "47534c3e"), ("S", "47534c3e")])
        self.assertEqual(log.getvalue().splitlines(), ["bezel 86", *replies, "end 545"])

    def test_short_capture(self):
        rows = [block(end, separate=True) for end in range(80, 465, 64)]
        log = StringIO()
        with (patch("run.check", side_effect=[35, 492]) as check,
              patch("run.command", side_effect=rows), redirect_stdout(StringIO())):
            capture_drift(None, log, 6, short=True)
        self.assertEqual([c.args[1:] for c in check.call_args_list], [("\x05", "47534c4b"), ("S", "47534c4b")])
        self.assertEqual(log.getvalue().splitlines(), ["short-bezel 35", *rows, "end 492"])

    def test_short_scan_windows_and_home(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "short.log"
            rows = ["short-bezel 35", block(80, {80: {140: 220}}, separate=True),
                    block(144, {81: {140: 240}}, separate=True), "end 164"]
            path.write_text("\n".join(rows))
            home = []
            run = drift.replay(path, on_bezel_report=lambda scan, p, h: home.append(scan) if h else None)
            self.assertEqual(home, [80, 81])
            self.assertEqual([run.block_for(i) for i in (17, 80, 81, 144, 145)], [1, 1, 2, 2, 3])
            self.assertIn("Scans 17–144", run.summary())
            with self.assertRaises(ValueError):
                run.block_for(16)
            with redirect_stdout(StringIO()) as out:
                selected = drift.replay(path, 2, 2, around=81)
            self.assertIn("81 A ", out.getvalue())
            self.assertIn("Scans 81–144", selected.summary())
            for scan in (80, 145):
                with self.assertRaisesRegex(ValueError, "outside"):
                    drift.replay(path, 2, 2, around=scan)

    def test_baselines_cannot_be_interchanged(self):
        for header in ("short-bezel 16", "short-bezel 80", "bezel 35", "drift 17"):
            with self.subTest(header=header), self.assertRaises(ValueError):
                drift.Run.from_header(header)
        # A heartbeat of 70 is valid for either program. Require the right
        # block number even when that initial check alone cannot distinguish them.
        for header, end in (("short-bezel 70", 128), ("bezel 70", 80)):
            with self.subTest(header=header), self.assertRaisesRegex(ValueError, "block"):
                drift.Run.from_header(header).add(block(end, separate=True))

    def test_corruption(self):
        record = block(128)
        prefix, body = record.rsplit(" ", 1)
        for field, value, error in ((2, 181, "maxima"), (286, 2, "index"),
                                    (285, 1, "channel"), (287, 1, "threshold")):
            words = list(struct.unpack("<796I", bytes.fromhex(body)))
            words[field] = value
            with self.subTest(field=field), self.assertRaisesRegex(ValueError, error):
                drift.decode(prefix + " " + pack(words), 128)
        with self.assertRaisesRegex(ValueError, "checksum"):
            drift.decode(record[:-1] + "f", 128)
        with self.assertRaisesRegex(ValueError, "index"):
            drift.decode(record, 128, previous_index=2)
        run = drift.Run(86)
        run.add(record)
        with self.assertRaisesRegex(ValueError, "block"):
            run.add(block(256))
        with self.assertRaisesRegex(ValueError, "restarted"):
            run.add(block(192).replace("/ 3552000 ", "/ 1000 "))
        with self.assertRaisesRegex(ValueError, "restarted"):
            run.finish(87)

    def test_replay_window_and_incomplete_runs(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.log"
            lines = ["drift 86", block(128, {127: {31: 500}}), block(192, {129: {31: 200}})]
            path.write_text("\n".join(lines))
            with self.assertRaisesRegex(ValueError, "incomplete"):
                drift.replay(path)
            path.write_text("\n".join(lines + ["end 220"]))
            with redirect_stdout(StringIO()) as out:
                run = drift.replay(path, 2, 2, around=129)
            self.assertIn("129 A  screen 31=200", out.getvalue())
            self.assertEqual(run.maximum[0][31], 200)
            self.assertEqual(run.crossings[0][31], 1)
            self.assertEqual(run.span, 0)
            self.assertEqual(drift.replay(path).span, 64 * 18500)
            with self.assertRaisesRegex(ValueError, "range"):
                drift.replay(path, 1, 3)
            with self.assertRaisesRegex(ValueError, "outside"):
                drift.replay(path, 2, 2, around=127)

    def test_contact_runs(self):
        # Stay on screen across a block boundary, slide to the bezel, lift and tap again.
        with TemporaryDirectory() as folder:
            path = Path(folder) / "slide.log"
            lines = ["drift 86", block(128, {127: {0: 200}, 128: {1: 500, 140: 180}}),
                     block(192, {129: {3: 210}, 130: {3: 350, 140: 350}, 131: {140: 600},
                                 133: {140: 200}, 192: {2: 180}}), "end 220"]
            path.write_text("\n".join(lines))
            with redirect_stdout(StringIO()) as out:
                drift.replay(path, contacts=True)
            rows = out.getvalue().splitlines()
            self.assertEqual(len(rows), 3)
            self.assertIn("127–131  screen to bezel, 1 switch, 3 screen, 2 bezel, overlap 2", rows[0])
            self.assertIn("screen peak 500 on 1, bezel peak 600", rows[0])
            self.assertIn("133–133  bezel to bezel", rows[1])
            self.assertIn("192–192  screen to screen", rows[2])

    def test_a4_bezel(self):
        idle = drift.replay(EXAMPLES / "a4-bezel-idle.log.gz")
        self.assertEqual((idle.blocks, idle.screen, idle.bezel), (10, 0, 0))
        with redirect_stdout(StringIO()) as out:
            run = drift.replay(EXAMPLES / "a4-bezel-touch.log.gz", contacts=True)
        self.assertEqual((run.blocks, run.screen, run.bezel), (56, 390, 859))
        rows = out.getvalue().splitlines()
        self.assertEqual(len(rows), 10)
        self.assertIn("811–982  bezel to bezel, 0 switches, 0 screen, 172 bezel, overlap 0", rows[3])
        self.assertIn("1908–2059  screen to bezel, 1 switch, 118 screen, 34 bezel, overlap 11", rows[7])
        self.assertIn("2362–2515  bezel to screen, 1 switch, 108 screen, 46 bezel, overlap 4", rows[8])
        self.assertIn("winner changes 68, region changes 2", rows[9])
        self.assertIn("2799–3471  bezel to bezel, 68 switches, 102 screen, 571 bezel, overlap 259", rows[9])

    def test_a4_independent_bezel(self):
        idle = drift.replay(EXAMPLES / "a4-independent-bezel-idle.log.gz")
        self.assertEqual((idle.blocks, idle.screen, idle.bezel), (14, 0, 0))
        path = EXAMPLES / "a4-independent-bezel-touch.log.gz"
        with redirect_stdout(StringIO()) as out:
            run = drift.replay(path, contacts=True)
        self.assertEqual((run.blocks, run.screen, run.bezel, run.both), (56, 1041, 938, 353))
        rows = out.getvalue().splitlines()
        self.assertEqual(len(rows), 8)
        self.assertIn("screen to bezel, 2 switches, 117 screen, 32 bezel, overlap 11", rows[4])
        self.assertIn("bezel to screen, 2 switches, 65 screen, 27 bezel, overlap 5", rows[5])
        self.assertIn("bezel to bezel, 2 switches, 196 screen, 713 bezel, overlap 196", rows[6])
        self.assertIn("winner changes 0, region changes 2", rows[6])
        self.assertIn("screen to screen, 2 switches, 640 screen, 141 bezel, overlap 141", rows[7])
        with redirect_stdout(StringIO()) as trace:
            drift.replay(path, around=2219)
        self.assertIn("report (293, 445) + bezel", trace.getvalue())

    def test_idle_recording(self):
        run = drift.replay(EXAMPLES / "drift-idle.log.gz")
        self.assertEqual((run.blocks, run.span), (52, 60_874_000))
        self.assertEqual((run.screen, run.bezel), (0, 0))
        self.assertEqual([(max(m[:140]), m[140]) for m in run.maximum], [(26, 21), (23, 18)])
        self.assertEqual([sum(c) for c in run.crossings], [0, 0])

    def test_touch_recording(self):
        path = EXAMPLES / "drift-touch.log.gz"
        run = drift.replay(path)
        self.assertEqual((run.screen, run.bezel), (80, 103))
        self.assertEqual(run.first_crossing, [555, 554])
        self.assertEqual([row[140] for row in run.crossings], [1, 1])
        self.assertEqual([row[140] for row in run.samples], [51, 52])
        self.assertEqual([(max(m[:140]), m[140]) for m in run.maximum], [(769, 923), (776, 926)])
        with redirect_stdout(StringIO()) as trace:
            drift.replay(path, around=554)
        self.assertIn("553 A ", trace.getvalue())
        self.assertIn("554 B ", trace.getvalue())

    def test_bulk_read_framing(self):
        old = block(128)
        new = block(192).replace(" 192 ", " 193 q11 t425000 ")
        lines = [old, new, "ERROR drift queue full at 1280 (16 blocks)"]
        port = BytesIO("".join(line + "\n" for line in lines).encode())
        for line in lines:
            self.assertEqual(read_drift_reply(port).decode(), line + "\n")
        for partial in (b"", b"/ short", new.encode()):
            with self.assertRaisesRegex(RuntimeError, "incomplete"):
                read_drift_reply(BytesIO(partial))

    def test_a4_paused_host(self):
        path = EXAMPLES / "drift-stress-a4.log.gz"
        run = drift.replay(path)
        self.assertTrue(run.separate)
        self.assertEqual((run.blocks, run.span), (40, 45_774_000))
        self.assertEqual((run.screen, run.bezel, run.max_lag), (0, 0, 1))
        # The Mac paused after blocks 3 and 19. Both backlogs drained.
        for first in (4, 20):
            self.assertEqual(drift.replay(path, first, first).max_pending, 7)
            self.assertEqual(drift.replay(path, first + 7, first + 7).max_pending, 0)

    def test_short_bezel_after_host_pauses(self):
        path = EXAMPLES / "short-bezel-stress-a4.log.gz"
        run = drift.replay(path)
        self.assertEqual((run.baseline, run.blocks, run.span), (16, 40, 45_794_918))
        self.assertEqual((run.screen, run.bezel, run.max_lag), (0, 0, 1))
        self.assertIn("Scans 17–2576", run.summary())
        for first in (4, 20):
            self.assertEqual(drift.replay(path, first, first).max_pending, 7)
            self.assertEqual(drift.replay(path, first + 7, first + 7).max_pending, 0)

    def test_buffered_capture_and_replay(self):
        # The host drains ten waiting blocks immediately. Elapsed time
        # comes from acquisition on the ESP32, even while catching up.
        lines = [block(n).replace(f" {n} ", f" {n + 1} q{10-i} t{400000+i} ")
                 for i, n in enumerate(range(128, 769, 64))]
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.log"
            with (patch("run.check", side_effect=[86, 801]), patch("run.command", side_effect=lines) as cmd,
                  path.open("w") as log, redirect_stdout(StringIO())):
                capture_drift(None, log, 11)
            self.assertEqual(cmd.call_count, 11)
            self.assertTrue(all(c.kwargs["drift_block"] for c in cmd.call_args_list))
            run = drift.replay(path)
            self.assertEqual((run.blocks, run.span), (11, 11840000))
            self.assertEqual((run.max_pending, run.max_copy_us, run.max_lag), (10, 400010, 1))
            self.assertIn("Max pending 10 blocks", run.summary())
            self.assertEqual(drift.replay(path, 8, 11).max_pending, 3)
        for timing in ("q17 t1", "q0 t0", "q2", "t400000", "q-1 t2"):
            with self.subTest(timing=timing), self.assertRaises(ValueError):
                drift.Run(86).add(lines[0].replace("q10 t400000", timing))

    def test_queue_overflow_invalidates_even_final_status(self):
        log = StringIO()
        rows = [block(n) for n in range(128, 513, 64)]
        with (patch("run.check", side_effect=[86, RuntimeError("drift queue full")]),
              patch("run.command", side_effect=rows), redirect_stdout(StringIO()),
              self.assertRaisesRegex(RuntimeError, "queue full")):
            capture_drift(None, log, 6)
        self.assertTrue(log.getvalue().endswith("error drift queue full\n"))

    def test_capture(self):
        log = StringIO()
        replies = [block(n) for n in range(128, 513, 64)]
        with (patch("run.check", side_effect=[86, 545]) as check,
              patch("run.command", side_effect=replies) as cmd, redirect_stdout(StringIO())):
            capture_drift(None, log, 6)
        self.assertEqual([c.args[1:] for c in check.call_args_list], [("+", "47534c38"), ("S", "47534c38")])
        self.assertEqual([c.args[1] for c in cmd.call_args_list], ["/"] * 7)
        self.assertEqual(log.getvalue().splitlines(), ["drift 86", *replies, "end 545"])

    def test_capture_stopped(self):
        log = StringIO()
        with (patch("run.check", return_value=86), patch("run.command", side_effect=[block(128), RuntimeError("stopped")]),
              redirect_stdout(StringIO()), self.assertRaisesRegex(RuntimeError, "stopped")):
            capture_drift(None, log, 6)
        self.assertEqual(log.getvalue().splitlines(), ["drift 86", block(128), "error stopped"])
