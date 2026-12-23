import unittest

from lab.rise_tracking import Audit, controls, predictions, recordings, remote_cells


class RiseTrackingTests(unittest.TestCase):
    def test_recorded_contacts_and_releases(self):
        audit = Audit()
        candidates = []
        for name, rows in recordings():
            with self.subTest(recording=name):
                frames = list(predictions(rows))
                audit.add(frames)
                active = False
                for frame in frames:
                    points, home, cancel = frame.report
                    self.assertFalse(home or cancel)
                    self.assertEqual(frame.pulse, bool(points or active))
                    active = bool(points)
                    if active:
                        self.assertEqual([finger for finger, _ in points], [1])
                self.assertFalse(active)
                for scan, channel, ceiling, neighbor in remote_cells(rows, frames):
                    candidates.append((name, scan, channel, ceiling, neighbor))
        self.assertEqual(audit, Audit(runs=34, scans=34850, ordinary=1020, extra=32,
                                      releases=70, recovered=4, extended=6))
        self.assertEqual(candidates, [("94/6", 600, 73, 405, 508)])

    def test_secondary_peak_controls(self):
        # Characterize experiment 126, including the unwanted second ID
        # and cancellation. The same isolated corner alone fails the gate.
        center = (288, 480)
        expected = {
            "center": ([(1, center)], False, False),
            "isolated corner": ([], False, False),
            "center and corner": ([(1, (32, 864)), (2, center)], False, False),
            "center and both corners": ([], False, True),
        }
        for name, rows in controls():
            with self.subTest(case=name):
                frames = list(predictions(rows))
                self.assertEqual(frames[0].report, ([], True, False))
                self.assertEqual([f.pulse for f in frames[:3]], [True, True, False])
                self.assertFalse(any(frames[4].shifts))
                self.assertEqual([i for i, x in enumerate(frames[5].shifts) if x], [0, 62, 67, 139])
                self.assertEqual(frames[6].report, expected.pop(name))
                active = name != "isolated corner"
                self.assertEqual(frames[6].extra, active)
                self.assertEqual([f.pulse for f in frames[6:9]], [active, active, False])
                self.assertEqual(frames[7].report, ([], False, False))
        self.assertFalse(expected)
