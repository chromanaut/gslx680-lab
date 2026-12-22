import unittest

from lab.rebound_margins import collect, groups, margins, phase


class ReboundMarginTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = collect()

    def test_windows_exclude_the_tap_and_its_edges(self):
        self.assertEqual([phase(i, (4, 6)) for i in range(10)],
                         ["quiet"] + ["lead"] * 3 + ["tap"] * 2 + ["release"] * 3 + ["quiet"])
        self.assertEqual(phase(9, (10, 10)), "no tap")
        self.assertEqual({key: len(rows) for key, rows in self.data.items()}, {
            ("Lite", "no tap"): 3924, ("Lite", "quiet"): 7708, ("Lite", "lead"): 36,
            ("Lite", "tap"): 70, ("Lite", "release"): 36,
            ("A4", "no tap"): 2487, ("A4", "prior edge"): 823, ("A4", "quiet"): 343,
            ("A4", "lead"): 42, ("A4", "tap"): 52, ("A4", "release"): 42})

    def test_group_needs_a_corrected_peak_and_physical_neighbors(self):
        shifts = {52: 120, 57: 150, 62: 180, 67: 170, 120: 300}
        self.assertEqual(list(groups(shifts, 4)), [(52, 57, 62, 67)])
        shifts[62] = 179
        self.assertFalse(list(groups(shifts, 3)))

    def test_distance_and_shared_rise_must_be_simultaneous(self):
        cells = (52, 57, 62)
        raw = {52: -40, 57: 51, 62: -7}
        changes = [{52: 100, 57: 65, 62: 2}, {52: 4, 57: 90, 62: 96}]
        result = margins(raw, changes, [cells])
        self.assertEqual((result.distance, result.shared), (51, 4))
        self.assertIsNone(margins(raw, changes, []))

    def test_actual_four_cell_failure_recording(self):
        rows = [r for r in self.data["Lite", "no tap"] if r.trial == "94/5"]
        corrected = [r for r in rows if r.quads]
        closest = min(corrected, key=lambda r: r.quads.distance)
        self.assertEqual((closest.scan, closest.quads.distance), (991, 441))
        self.assertEqual(closest.quads.closest, (62, 67, 72, 77))
        self.assertEqual(closest.quads.values, (-441, -439, -420, -426))
        self.assertLess(max(r.peak for r in corrected), 0)

    def test_no_backdating_and_no_threshold_crossings_outside_taps(self):
        for device, count, crossings in (("Lite", 70, 69), ("A4", 41, 41)):
            peaks = [r.peak for r in self.data[device, "tap"] if r.peak is not None]
            self.assertEqual(len(peaks), count)
            self.assertEqual(sum(v >= 180 for v in peaks), crossings)
        outside = [r.peak for (_, label), rows in self.data.items() if label != "tap"
                   for r in rows if r.peak is not None]
        self.assertEqual(max(outside), 54)
        quiet = [r for (_, label), rows in self.data.items()
                 if label in ("no tap", "quiet", "prior edge") for r in rows]
        self.assertEqual(max(r.triples.shared for r in quiet if r.triples), 18)
        self.assertEqual(max(r.quads.shared for r in quiet if r.quads), 15)
