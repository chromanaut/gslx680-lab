import gzip
from pathlib import Path
import unittest

import held
from recovery import CLOSED, Recovery


EXAMPLES = Path(__file__).with_name("examples")


def at_lift(first=2, late=1, scan=70):
    rule = Recovery(first + late, stable=6, window=1024, join=True)
    for n in range(scan - 5, scan + 1):
        # Both groups drop together, but the last channels take a scan to settle.
        delta = -320 if n == scan - 5 else -600
        rule.step(n, [-500] * first + [delta] * late)
    return rule


class JoinTests(unittest.TestCase):
    def test_five_stable_scans(self):
        # A settling scan leaves five usable readings before the tap.
        for stable, expected in ((5, 536), (6, 0)):
            rule = Recovery(2, stable=stable, window=1024, join=True)
            rule.step(65, [-300, -300])
            for scan in range(66, 71):
                self.assertEqual(rule.step(scan, [-600, -600]), -600)
            self.assertEqual(rule.step(71, [0, 0]), expected)

    def test_five_scan_follow_up(self):
        for count, state in ((1, 0), (2, 69), (12, 69), (13, CLOSED)):
            rule = Recovery(count + 1, stable=5, window=1024, join=True)
            rule.step(65, [-500] * count + [-320])
            for scan in range(66, 70):
                self.assertEqual(rule.state, 0)
                rule.step(scan, [-500] * count + [-600])
            self.assertEqual(rule.state, state)
            rule.step(70, [-500] * count + [-600])
            if count == 1:
                self.assertEqual(rule.state, 70)  # first pair, no isolated correction
            self.assertEqual(rule.shift[-1], 536 if count <= 2 else 0)
            self.assertEqual(rule.shift[:-1], [436 if count <= 12 else 0] * count)

    def test_one_follow_up(self):
        rule = at_lift(late=2)
        self.assertEqual(rule.shift, [436, 436, 0, 0])
        self.assertEqual(rule.step(71, [-470, -500, -600, -400]), -34)
        self.assertEqual(rule.state, 70)
        self.assertEqual(rule.shift, [436, 436, 536, 0])
        for scan in range(72, 80):
            self.assertEqual(rule.step(scan, [-500, -500, -300, -600]), 236)
        self.assertEqual(rule.shift, [436, 436, 536, 0])

    def test_freeze_at_contact_or_deadline(self):
        for scan, signal in ((70, -256), (1088, -500)):
            rule = at_lift(scan=scan)
            rule.step(scan + 1, [signal, -500, -600])
            self.assertEqual(rule.shift, [436, 436, 0])
        rule = at_lift()
        rule.step(71, [-500, -500, -600], (70 << 16) | 180)
        self.assertEqual(rule.shift, [436, 436, 0])

    def test_group_limits(self):
        for count, state in ((1, 0), (13, CLOSED)):
            rule = at_lift(first=count)
            self.assertEqual(rule.state, state)
            self.assertFalse(any(rule.shift))
        rule = at_lift(first=11)
        rule.step(71, [-500] * 11 + [-600])
        self.assertEqual(rule.shift, [436] * 11 + [536])
        rule = at_lift(first=11, late=2)
        rule.step(71, [-500] * 11 + [-600, -600])
        self.assertEqual(rule.shift, [436] * 11 + [0, 0])
        rule = at_lift()
        rule.step(71, [-500, -500, -600], overflow=True)
        self.assertEqual(rule.shift, [436, 436, 0])

    def test_trace_format(self):
        first = "003e01b4 004301b4"
        self.assertEqual(held.lift_groups(f"2 3 {first} 003d0218"), ({62: 436, 67: 436}, {61: 536}, False))
        self.assertEqual(held.lift_groups(f"2 13 {first}"), ({62: 436, 67: 436}, {}, True))
        for bad in (f"1 2 {first}", f"2 3 {first}", f"2 3 {first} 003e0160",
                    f"2 3 {first} 008d0074", f"2 3 {first} 008c0073", f"2 3 {first} 000005c1"):
            with self.assertRaises(ValueError):
                held.lift_groups(bad)

    def test_previous_misses(self):
        messages = []
        held.replay(EXAMPLES / "six-window.log.gz", messages.append, compare=True)
        self.assertEqual([m for m in messages if m.startswith("Trial ")], [
            "Trial 8 two-row tap peak at recorded commit, without join 118, with join 455"])

    def test_idle(self):
        for mode, label, peak in (("join", "join", 26), ("five", "five-scan", 25)):
            with self.subTest(mode=mode):
                messages = []
                path = EXAMPLES / f"{mode}-idle.log.gz"
                self.assertEqual(held.replay(path, messages.append), f"{label} recovery idle  30/30 clean trials")
                self.assertEqual(messages[0], "Idle reference stayed clear through scan 1089")
                with gzip.open(path, "rt") as log:
                    peaks = [int(line.split()[4], 16) & 0xffff for line in log if line.startswith(")")]
                self.assertEqual((len(peaks), max(peaks)), (3905, peak))

    def test_trace_at_follow_up(self):
        def frame(scan, last):
            return (f") {scan} {scan} 00000000 {70 << 16 if scan >= 70 else 0:08x} "
                    f"fe0cfe0c {last & 0xffff:08x}" + " 00000000" * 8)

        def follow(trace):
            start = held.Start("# 0" + " 00008000" * 40, tag="#")
            for scan in range(65, 71):
                start.frame(frame(scan, -320 if scan == 65 else -600))
            start.frame(frame(71, -600) + trace)
            return start

        initial = "003c01b4 003d01b4"
        start = follow(f" + 2 3 {initial} 003e0218")
        self.assertEqual(start.rule.shift[:3], [436, 436, 536])
        for bad in ("", f" + 2 2 {initial}", f" + 2 3 {initial} 003e0219", " + 2 3 003c01b5 003d01b4 003e0218"):
            with self.assertRaisesRegex(ValueError, "correction"):
                follow(bad)
        with self.assertRaisesRegex(ValueError, "unexpected correction"):
            start.frame(frame(72, -600) + f" + 2 3 {initial} 003e0218")

    def test_fresh_gestures(self):
        messages = []
        result = held.replay(EXAMPLES / "join-window.log.gz", messages.append, compare=True)
        self.assertEqual(result.splitlines()[0], "join recovery window  6/6 quick, 3/3 long clean trials, 0 unresolved")
        for stable, line in zip((6, 5), result.splitlines()[-2:], strict=True):
            self.assertIn(f"{stable} stable, 1024 window, follow-up  6/6 quick, 3/3 long clean trials", line)
        self.assertEqual(sum("early reports 0, contacts 1, clean" in m for m in messages), 9)
        corrections = [m for m in messages if m.startswith("Corrections")]
        self.assertEqual(len(corrections), 9)
        self.assertEqual(corrections[0], "Corrections at 166 {52: 242, 62: 672, 67: 436}, next scan {57: 116, 72: 124}")
        self.assertTrue(all(m.endswith("next scan {}") for m in corrections[1:]))
        self.assertFalse(any(m.startswith("Trial ") for m in messages))

    def test_five_scan_gestures(self):
        messages = []
        result = held.replay(EXAMPLES / "five-window.log.gz", messages.append, compare=True)
        lines = result.splitlines()
        self.assertEqual(lines[0], "five-scan recovery window  6/6 quick, 3/3 long clean trials, 0 unresolved")
        self.assertIn("6 stable, 1024 window, follow-up  4/6 quick, 3/3 long", lines[-2])
        self.assertIn("5 stable, 1024 window, follow-up  6/6 quick, 3/3 long", lines[-1])
        self.assertEqual(sum("early reports 0, contacts 1, clean" in m for m in messages), 9)
        self.assertEqual([m for m in messages if m.startswith("Trial ")], [
            "Trial 5 two-row tap peak at recorded commit, without join 272, with join 691"])
