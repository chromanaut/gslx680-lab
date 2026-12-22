import unittest

from lab.post_lift_neighbors import groups, phase, strengths


class NeighborWindowTests(unittest.TestCase):
    def test_windows_separate_both_releases_and_the_approach(self):
        self.assertEqual([phase(i, 1, 19, 20) for i in range(1, 30)],
                         ["Lift"] * 8 + ["Quiet"] * 2 + ["Approach"] * 8 +
                         ["Retap"] + ["Release"] * 8 + ["Tail"] * 2)
        self.assertEqual(phase(19, 1, 20, 20), "Quiet")

    def test_shared_movement_and_home_do_not_count(self):
        samples = [12] * 140 + [900]
        samples[52] += 25
        self.assertEqual(strengths([0] * 141, samples, 67), (0, 0))
        samples[57] += 24
        self.assertEqual(strengths([0] * 141, samples, 67), (24, 24))
        self.assertEqual(strengths([0] * 141, samples, 0), (0, 24))


class RecordedNeighborTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.data = groups()

    def test_one_quiet_coincidence_without_a_proposal(self):
        for device, count, maximum in (("A4", 5250, 16), ("Lite", 11368, 24)):
            quiet = self.data[device, "Quiet"] + self.data[device, "Tail"]
            self.assertEqual(len(quiet), count)
            self.assertEqual(max(r.anywhere for r in quiet), maximum)
            hits = [(r.exp, r.trial, r.scan, r.held) for r in quiet if r.anywhere >= 24]
            self.assertEqual(hits, [(90, 1, 579, 24)] if device == "Lite" else [])
        for (_, label), rows in self.data.items():
            if label != "Retap":
                self.assertFalse(any(r.proposed or r.retry or r.guard or r.two for r in rows))

    def test_approach_crossings_are_immediately_before_contact(self):
        for device, count in (("Lite", 10), ("A4", 0)):
            hits = [r.before_tap for r in self.data[device, "Approach"] if r.anywhere >= 24]
            self.assertEqual(hits, [1] * count)

    def test_only_one_real_partial_retry(self):
        for device, expected in (("A4", (23, 10, 13)), ("Lite", (70, 68, 68))):
            rows = self.data[device, "Retap"]
            self.assertEqual((len(rows), sum(r.guard for r in rows), sum(r.two for r in rows)), expected)
            self.assertFalse(any(r.guard and not r.two for r in rows))
            retries = [(r.exp, r.trial, r.scan, r.held) for r in rows if r.retry]
            self.assertEqual(retries, [(116, 6, 606, 43)] if device == "A4" else [])
