"""Experiment 142. Keep onset recovery separate from the second contact."""

import unittest

from lab import clear_history, slow_lifts
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.peaks import screen
from lab.rise_probe import grid, proposal


class HistoryTests(unittest.TestCase):
    def test_confirmation_window(self):
        drop = grid(62, 67)

        def signal(level):
            return proposal(drop, {62: level + 64, 67: 64, 72: 64, 66: 32})

        def hits(first, second, *, prior=115, rule="Grow4"):
            prefix = [grid(contact=(0,))] + [drop] * 8 + [signal(prior)]
            rows = prefix + [signal(first), signal(second), signal(330), drop, drop]
            outputs = clear_history.replay(rows, rule)[len(prefix):]
            return [i for i, out in enumerate(outputs) if out.report[0]]

        self.assertEqual(hits(180, 244, rule="Wait"), [])
        self.assertEqual(hits(180, 244, rule="Back4"), [0, 1, 2])
        self.assertEqual(hits(180, 244), [1, 2])
        self.assertEqual(hits(180, 243), [])  # No second chance on the third scan.
        self.assertEqual(hits(179, 244), [])
        self.assertEqual(hits(180, 244, prior=116), [0, 1, 2])  # Ordinary Wait path.

    def test_home_and_shift_changes_discard_history(self):
        base = grid(62, 67)
        shifts = tuple(320 if v else 0 for v in base)
        weak = proposal(base, {62: 179, 67: 64, 72: 64, 66: 32})
        strong = proposal(weak, {62: 65})
        anchor = weak[:140]
        for interruption in ("none", "Home", "shift"):
            history = clear_history.History(4)
            for row in (base, base, base, weak):
                history(row, shifts, anchor)
            if interruption == "Home":
                history(proposal(base, {140: 180}), shifts, anchor)
            if interruption == "shift":
                history(base, proposal(shifts, {62: 1}), anchor)
            self.assertEqual(history(strong, shifts, anchor),
                             base[:140] if interruption == "none" else anchor)

    def test_missed_join_and_surviving_id(self):
        start, frames = list(starts("slow-pairs-a4lite"))[3]
        solo, pair, tail = clear_history.phases(start, frames)
        rows = [f.samples for f in frames]
        expected = {
            "Wait": (0, 0, 0), "Back2": (0, 0, 0), "Wait+pair": (0, 0, 0),
            "Back4": (150, 0, 1), "Back8": (150, 0, 1),
            "Grow4": (149, 0, 1), "Grow8": (149, 0, 1), "Grow4+pair": (149, 189, 0),
        }
        self.assertEqual(set(expected), set(clear_history.RULES))
        for rule, (one, two, jumps) in expected.items():
            with self.subTest(rule=rule):
                outputs = clear_history.replay(rows, rule)
                counts = slow_lifts.score(start, frames, outputs)
                seen = [clear_history.locations(o) for o in outputs]
                self.assertEqual(seen[solo], [{}] * (150 - one) + [{"center": 1}] * one)
                bottom = {"bottom": 2 if two else 1}
                self.assertEqual(seen[pair], [{"center": 1, "bottom": 2}] * two
                                 + [bottom] * (190 - two))
                self.assertEqual(seen[tail], [bottom] * 92)
                self.assertEqual(counts["switch"], jumps)
                self.assertEqual(counts["pulse_diff"], 150 - one)
                self.assertFalse(counts["extra"] or counts["home"] or counts["cancel"])
                self.assertEqual(outputs[tail.stop], (([], False, False), True, False))
                self.assertFalse(any(o.pulse for o in outputs[tail.stop + 1:]))

    def test_earlier_gentle_hold(self):
        start, frames = list(starts("gentle-control-a4lite"))[1]
        rows = [f.samples for f in frames]
        for rule, scans in (("Wait", 405), ("Back4", 1), ("Grow4+pair", 405), ("Grow8", 407)):
            counts = slow_lifts.score(start, frames, clear_history.replay(rows, rule))
            self.assertEqual(counts["center"] - counts["center_miss"], scans)
            self.assertEqual(counts["center_runs"], 1)

    def test_earlier_pairs(self):
        runs = list(starts("secondary-pairs-a4lite"))[1::2]
        for (start, frames), expected in zip(runs, (0, 0, 0, 15, 237, 176), strict=True):
            rows = [f.samples for f in frames]
            wait = clear_history.replay(rows, "Wait")
            joined = clear_history.replay(rows, "Grow4+pair")
            added = 0
            for f, a, b in zip(frames, wait, joined, strict=True):
                if a == b:
                    continue
                self.assertEqual(a.report[1:], b.report[1:])
                self.assertEqual(a.pulse, b.pulse)
                self.assertEqual(len(a.report[0]), 1)
                self.assertEqual(len(b.report[0]), 2)
                self.assertEqual(len(screen(reference_values(start, f))[1]), 2)
                added += 1
            self.assertEqual(added, expected)
