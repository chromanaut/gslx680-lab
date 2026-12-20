import gzip
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab import drift
from lab.home import HomeButton, Release, replay, weak_edge
from lab.paths import EXAMPLES
from tests.test_drift import block


A4 = EXAMPLES / "a4-independent-bezel-touch.log.gz"
LITE = EXAMPLES / "lite-home-touch.log.gz"


class HomeTests(unittest.TestCase):
    def test_wait_for_release_and_reset_after_clear(self):
        button = HomeButton()
        self.assertIsNone(button.update(65, None, True))
        self.assertIsNone(button.update(66, (320, 832), True))
        self.assertIsNone(button.update(67, None, True))
        self.assertEqual(button.update(68, None, False), Release(65, 68, True))
        self.assertIsNone(button.update(69, None, True))
        self.assertEqual(button.update(70, None, False), Release(69, 70, False))
        self.assertIsNone(button.update(71, None, False))

    def test_independent_press_while_screen_remains_down(self):
        button = HomeButton()
        point = (320, 831)
        self.assertIsNone(button.update(65, point, False))
        for scan in (66, 68):
            self.assertIsNone(button.update(scan, point, True))
            self.assertEqual(button.update(scan + 1, point, False), Release(scan, scan + 1, False))

    def test_reject_winner_only_and_unreleased_recordings(self):
        with self.assertRaisesRegex(ValueError, "independent"):
            replay(EXAMPLES / "a4-bezel-touch.log.gz")
        with TemporaryDirectory() as folder:
            path = Path(folder) / "held.log"
            record = block(128, {128: {140: 250}}, separate=True)
            path.write_text(f"bezel 86\n{record}\nend 140\n")
            with self.assertRaisesRegex(ValueError, "before bezel release"):
                replay(path)

    def test_recordings(self):
        for name in ("a4-independent-bezel-idle", "lite-home-idle"):
            self.assertEqual(replay(EXAMPLES / f"{name}.log.gz"), [])
        self.assertEqual(replay(A4), [
            Release(459, 473, False), Release(508, 519, False),
            Release(1247, 1279, True), Release(1506, 1533, True),
            Release(1882, 2595, False), Release(3125, 3266, False),
        ])
        self.assertEqual(replay(LITE), [
            Release(500, 514, False), Release(543, 553, False),
            Release(1174, 1207, True), Release(1457, 1502, True),
            Release(1869, 1872, True), Release(2114, 2120, True),
            Release(2438, 2969, False), Release(3432, 3666, False),
        ])

    def test_weak_edge_requires_both_regions(self):
        self.assertTrue(weak_edge((320, 832), True, 243))
        self.assertFalse(weak_edge((320, 832), True, 244))
        self.assertFalse(weak_edge((320, 831), True, 180))
        self.assertFalse(weak_edge((320, 864), False, 180))
        self.assertFalse(weak_edge(None, True, 0))

    def test_edge_model_preserves_previous_home_decisions(self):
        for path, expected in ((A4, 2), (LITE, 4)):
            button = HomeButton()
            events = []
            removed = 0
            with gzip.open(path, "rt") as log:
                run = drift.Run(int(next(log).split()[1]), separate=True)
                for line in log:
                    if line.startswith("end "):
                        run.finish(int(line.split()[1]))
                        break
                    for f in run.add(line.strip()):
                        suppress = weak_edge(f.point, f.home, f.peak)
                        removed += suppress
                        event = button.update(f.scan, None if suppress else f.point, f.home)
                        if event is not None:
                            events.append(event)
            self.assertEqual(removed, expected)
            self.assertEqual(events, replay(path))

    def test_slides_with_missing_reports(self):
        # Keep the surrounding clear reports. Drop one contiguous group at every
        # position in the slide, including gaps that hide the whole bezel press.
        for path, slides in (
            (A4, [(1141, 1278), (1506, 1592)]),
            (LITE, [(1089, 1206), (1457, 1563), (1856, 1871), (2114, 2136)]),
        ):
            reports = []
            drift.replay(path, on_bezel_report=lambda *row: reports.append(row))
            for first, last in slides:
                rows = [r for r in reports if first - 1 <= r[0] <= last + 1]
                self.assertEqual(len(rows), last - first + 3)
                for count in range(1, 6):
                    for start in range(1, len(rows) - count):
                        button = HomeButton()
                        for row in rows[:start] + rows[start + count:]:
                            event = button.update(*row)
                            if event is not None:
                                self.assertTrue(event.cancelled, (path, rows[start][0], count))
                        self.assertIsNone(button.start)
