"""Spatial support for the first report of a recovered second finger."""

from collections import Counter
import unittest

from lab import clear_history, confirm_controls, confirm_pairs, mixed_traces, pair_shape as shape
from lab.baseline import starts


class PairShapeTests(unittest.TestCase):
    def test_separation(self):
        self.assertFalse(shape.wide({(1, -1), (1, 0), (1, 1)}))
        self.assertTrue(shape.wide({(1, 0), (-1, 1)}))
        self.assertTrue(shape.wide({(-1, 0), (1, 0)}))

    def test_only_gate_new_positions(self):
        candidate = confirm_pairs.Evidence((160, 460), 61, 210, {})
        point = shape.Shape(candidate, set(), set())
        nearby = {1: (128, 460)}
        pair = {1: (96, 460), 2: (500, 400)}
        supported = shape.Shape(candidate, {(1, 0), (-1, 1), (1, 1)}, {(1, 0), (-1, 1)})
        for rule in ("Three", "Wide", "Falloff"):
            self.assertEqual(shape.confirm(rule, point, None, nearby), candidate.point)
            self.assertEqual(shape.confirm(rule, point, None, pair), candidate.point)
            self.assertIsNone(shape.confirm(rule, point, point, {1: (96, 460)}))
            self.assertIsNone(shape.confirm(rule, supported, None, {}))
            self.assertEqual(shape.confirm(rule, supported, point, {}), candidate.point)

    def test_weak_hold(self):
        rows = list(confirm_controls.close_hold(model=shape.compare))
        paired = Counter(r for _, _, rules in rows for r in rules)
        self.assertEqual([paired[r] for r in shape.RULES], [145, 0, 137, 137, 137])
        self.assertEqual(rows[4], (552, 223, {"Close", "Three", "Wide", "Falloff"}))

    def test_falloff_at_panel_edge(self):
        missing = 0
        for name, _, _, rows in mixed_traces.inputs():
            if not name.startswith("two-finger-touch/"):
                continue
            outputs = dict(shape.compare(rows))
            scans = confirm_pairs.proposals(rows, measure=shape.measure)
            for (_, _, evidence), wide, falloff in zip(scans, outputs["Wide"], outputs["Falloff"], strict=True):
                if len(wide.report[0]) != 2 or len(falloff.report[0]) == 2:
                    continue
                current, _ = evidence
                y, x = shape.POSITION[current.candidate.peak]
                # Even perfect attenuation cannot supply two rays here.
                available = {(dy, dx) for dy, dx in current.support
                             if 0 <= y + 2 * dy < 14 and 0 <= x + 2 * dx < 10}
                self.assertTrue(shape.wide(current.support))
                self.assertFalse(shape.wide(available))
                missing += 1
        self.assertEqual(missing, 115)

    def test_disturbances(self):
        totals = shape.stress()
        self.assertEqual(len(totals), 9 * len(shape.RULES))
        extra = {"Row": (180, 44, 180, 0, 0), "Band": (196, 60, 196, 196, 0),
                 "Local": (196, 60, 196, 196, 196)}
        for rule in shape.RULES:
            old = Counter()
            for (variant, name), counts in totals.items():
                if name != rule:
                    continue
                self.assertEqual((counts["cases"], counts["lingering"], counts["switches"]),
                                 (240, 0, 0))
                if variant in extra:
                    self.assertEqual(counts["false"], extra[variant][shape.RULES.index(rule)])
                else:
                    old.update(counts)
            self.assertEqual(old["cases"], 1440)
            self.assertEqual(old["false"], {"Close": 330, "Grow": 104}.get(rule, 0))

    def test_recorded_joins(self):
        added = Counter()
        for name, n, rule, counts in confirm_controls.live(model=shape.compare):
            self.assertFalse(counts["switches"] or counts["never"] or counts["added split"])
            if name == "secondary-pairs":
                added[rule] += counts["added"]
                self.assertEqual(counts["delay samples"], int(n in (4, 5)))
            else:
                self.assertEqual(counts["pairs"], (169, 189, 0)[n - 1])
                self.assertFalse(counts["delayed"])
        self.assertEqual(added, dict.fromkeys(shape.RULES, 427))

    def test_reference_rules_and_surviving_id(self):
        start, frames = list(starts("slow-pairs-a4lite"))[3]
        _, together, tail = clear_history.phases(start, frames)
        rows = [f.samples for f in frames]
        original = dict(confirm_pairs.compare(rows))
        for rule, outputs in shape.compare(rows):
            if rule in original:
                self.assertEqual(outputs, original[rule])
            points = [clear_history.locations(o) for o in outputs]
            self.assertEqual(points[together], [{"center": 1, "bottom": 2}] * 189
                             + [{"bottom": 2}])
            self.assertEqual(points[tail], [{"bottom": 2}] * 92)
            self.assertEqual(outputs[tail.stop], (([], False, False), True, False))
            self.assertFalse(any(o.pulse for o in outputs[tail.stop + 1:]))
