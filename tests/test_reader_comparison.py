"""Experiment 180. Reader cancellation, split contacts and false presses."""

import unittest
from types import SimpleNamespace

from lab import abrupt_retry, reader_comparison as reader
from lab.baseline import starts


def report(*points, cancel=False):
    return SimpleNamespace(report=(list(points), False, cancel))


CENTER = (1, (320, 448))
BOTTOM = (1, (320, 790))
OTHER = (2, (320, 790))
CLEAR = report()


class ReaderComparisonTests(unittest.TestCase):
    def test_cancel_suppresses_survivor_until_clear(self):
        for stop in (report(CENTER, OTHER), report(OTHER), report(cancel=True)):
            stream = [report(CENTER), stop, report(OTHER), CLEAR, report(OTHER), CLEAR]
            self.assertEqual(list(reader.contacts(stream)), [
                reader.Contact(0, 1, "cancel", ()), reader.Contact(4, 5, "lift", ()),
            ])
        self.assertEqual(list(reader.contacts([report(CENTER, OTHER), report(CENTER), CLEAR])), [])

    def test_same_id_transition_and_open_tail(self):
        stream = [report(CENTER), report(BOTTOM), CLEAR, report(CENTER)]
        self.assertEqual(list(reader.contacts(stream)), [
            reader.Contact(0, 2, "lift", (1,)), reader.Contact(3, 4, "open", ()),
        ])

    def test_late_continuation_and_new_press_are_distinct(self):
        frames = [SimpleNamespace(down=i == 0) for i in range(5)]
        c = reader.score(frames, [report(CENTER), report(CENTER), CLEAR, report(CENTER), CLEAR])
        self.assertEqual((c["hit"], c["late"], c["new"], c["extra"], c["lift"]), (1, 2, 1, 1, 2))
        self.assertFalse(c["single"])

    def test_separate_tap_and_hold(self):
        _, frames = list(starts("secondary-pairs-a4lite"))[1]
        self.assertEqual(list(reader.windows("secondary-pairs", 1, frames)),
                         [("tap", 384, 570), ("hold", 570, None)])

    def test_center_to_bottom_handoff(self):
        _, frames = list(starts("slow-pairs-a4lite"))[3]
        outcomes = {}
        for rule, out in reader.predictions([f.samples for f in frames]):
            event, = reader.contacts(out[384:])
            outcomes[rule] = (event.first + 401, event.end, [i + 401 for i in event.jumps])
        self.assertEqual(outcomes, {"Five": (750, "lift", []), "Confirmed": (750, "lift", []),
                                    "Abrupt": (601, "lift", [750])})

    def test_first_gentle_hold_splits_and_normal_control(self):
        rounds = list(starts("retry-holds-a4lite"))[1::2]
        for (_, frames), expected in zip(rounds[:2], ((5, 5, 1), (7, 1, 1)), strict=True):
            for (_, outputs), presses in zip(reader.predictions([f.samples for f in frames]), expected, strict=True):
                counts = reader.score(frames[384:], outputs[384:])
                self.assertEqual((counts["presses"], counts["lift"], counts["new"]), (presses, presses, 0))

    def test_false_press_completes_a_reader_gesture(self):
        window = next(w for d, n, i, w in abrupt_retry.windows(12) if (d, n, i) == ("a4", 1, 42))
        rows = next(rows for label, depth, rows in abrupt_retry.disturbances(window)
                    if (label, depth) == ("hold", 320))
        events = {rule: list(reader.contacts(out[-12:])) for rule, out in reader.predictions(rows)}
        self.assertEqual(events, {"Five": [], "Confirmed": [], "Abrupt": [reader.Contact(4, 5, "lift", ())]})
