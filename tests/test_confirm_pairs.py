"""One-scan confirmation, measured joins and synthetic disturbances."""

from collections import Counter
import unittest

from lab import clear_history, confirm_controls, confirm_pairs as pairs, false_pairs
from lab.baseline import starts


class ConfirmPairTests(unittest.TestCase):
    def test_confirmation_boundaries(self):
        first = pairs.Evidence((160, 460), 61, 180, {51: 0})
        second = pairs.Evidence((192, 460), 61, 244, {51: 64})

        def check(current, previous=None):
            return pairs.confirm("Expand", current, first, previous or {})

        self.assertEqual(check(second), second.point)
        for change in (dict(point=(193, 460)), dict(peak=66), dict(level=243),
                       dict(support={51: 63}), dict(support={52: 64})):
            self.assertIsNone(check(second._replace(**change)))
        # A previous pair gets one pitch. A solo point gets half a pitch.
        prior = {1: (96, 460), 2: (500, 400)}
        self.assertEqual(check(first, prior), first.point)
        self.assertIsNone(check(first, {1: (96, 460)}))
        self.assertIsNone(check(first, {**prior, 1: (95, 460)}))
        self.assertIsNone(pairs.confirm("Tight", first, None, prior))

    def test_missing_scan_breaks_confirmation(self):
        for variant, data, start, _ in pairs.challenges():
            if variant != "Ramp":
                continue
            i = start + 1
            scans = list(pairs.proposals(data))
            if not scans[i][2] or not scans[i + 1][2]:
                continue
            self.assertIsNotNone(scans[i + 1][2][1])
            # Insert a bottom-only sample between the two eligible peaks.
            interrupted = list(pairs.proposals(data[:i + 1] + [data[start + 7]] + data[i + 1:]))
            self.assertIsNone(interrupted[i + 1][2])
            self.assertIsNone(interrupted[i + 2][2][1])
            break
        else:
            self.fail("no consecutive candidates")

    def test_false_contacts(self):
        totals = pairs.stress()
        expected = {
            "Corner": (66, 0, 0, 0, 0, 0),
            "Bottom": (66, 66, 66, 0, 0, 0),
            "Two neighbors": (66, 66, 66, 0, 0, 0),
            "Move": (80, 66, 0, 0, 0, 0),
            "Ramp": (66, 66, 66, 52, 52, 0),
            "Together": (132, 132, 132, 52, 52, 52),
        }
        for name, cases in expected.items():
            for rule, count in zip(pairs.RULES, cases, strict=True):
                scores = totals[name, rule]
                self.assertEqual((scores["cases"], scores["false"]), (240, count))
                self.assertEqual((scores["switches"], scores["lingering"]), (0, 0))

    def test_recorded_pairs(self):
        added = Counter()
        for name, n, rule, counts in confirm_controls.live():
            self.assertFalse(counts["switches"] or counts["never"] or counts["added split"])
            if name == "secondary-pairs":
                added[rule] += counts["added"]
                delay = n == 5 or (n == 4 and rule != "Open")
                self.assertEqual(counts["delay samples"], int(delay))
            else:
                self.assertEqual(counts["pairs"], (169, 189, 0)[n - 1])
                self.assertFalse(counts["delayed"])
        self.assertEqual([added[r] for r in pairs.RULES], [428, 427, 427, 419, 427, 427])

    def test_weak_masked_hold(self):
        rows = list(confirm_controls.close_hold())
        self.assertEqual([(i, level) for i, level, _ in rows[3:6]],
                         [(551, 229), (552, 223), (553, 203)])
        paired = Counter(rule for _, _, rules in rows for rule in rules)
        self.assertEqual((paired["Open"], paired["Close"], paired["Grow"]), (150, 145, 0))

    def test_surviving_id_and_release(self):
        start, frames = list(starts("slow-pairs-a4lite"))[3]
        _, together, tail = clear_history.phases(start, frames)
        rows = [f.samples for f in frames]
        for rule, outputs in pairs.compare(rows):
            if rule == "Open":
                self.assertEqual(outputs, false_pairs.replay(rows, "Open"))
            locations = [clear_history.locations(o) for o in outputs]
            self.assertEqual(locations[together], [{"center": 1, "bottom": 2}] * 189
                             + [{"bottom": 2}])
            self.assertEqual(locations[tail], [{"bottom": 2}] * 92)
            self.assertEqual(outputs[tail.stop], (([], False, False), True, False))
            self.assertFalse(any(o.pulse for o in outputs[tail.stop + 1:]))
