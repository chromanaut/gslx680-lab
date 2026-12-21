import unittest

from lab.lift_support import IDLE, LIGHT, PAIRS, calibration, checks, counts, grids, samples


class SupportTests(unittest.TestCase):
    def test_support_boundaries_and_original_hold(self):
        self.assertEqual(checks(-57, 56, 0), (True, True, True, True))
        self.assertEqual(checks(32, -65, 1), (True, False, False, False))
        self.assertEqual(checks(-64, 32, 0), (True, True, True, True))
        self.assertEqual(checks(31, 31, -1), (False, False, True, True))

    def test_only_screen_background_counts(self):
        grid = [0] * 140 + [1000] * 10
        banks = [(86, 96, 96)]
        broad = list(samples([grid], banks, idle=True, broad=128))
        local = list(samples([grid], banks, idle=True, local=(128, 128)))
        self.assertEqual(counts(broad), [4, 4, 0, 0])
        self.assertEqual(counts(local), [4, 4, 4, 4])

    def test_exclude_ambiguous_controls(self):
        banks = [(86, 99, 104)]
        with self.assertRaisesRegex(ValueError, "light sample"):
            list(samples([[0] * 140], banks))
        with self.assertRaisesRegex(ValueError, "broad injection"):
            list(samples([[52] * 140], banks, idle=True, broad=128))
        with self.assertRaisesRegex(ValueError, "witness alone"):
            list(samples([[0] * 140], banks, idle=True, local=(279, 0)))

    def test_recorded_placements(self):
        banks = calibration()
        self.assertEqual(banks, [(86, 99, 104), (86, 102, 110)])
        self.assertEqual(PAIRS, ((77, 82), (82, 76), (76, 62), (62, 77)))
        light = [c for name in LIGHT for c in samples(grids(name), banks)]
        self.assertEqual(len(light), 1064)
        self.assertEqual(counts(light), [798, 498, 798, 404])
        self.assertEqual({c.pair for c in light if not c.accepted[0]}, {(82, 76)})
        self.assertEqual(min(c.peak for c in light), -87)

    def test_recorded_noise_and_injected_rises(self):
        banks = calibration()
        quiet = [d for name in IDLE for d in grids(name)]
        idle = list(samples(quiet, banks, idle=True))
        self.assertEqual(len(idle), 4896)
        self.assertEqual(max(c.peak for c in idle), -78)
        self.assertEqual(counts(idle), [0] * 4)
        self.assertEqual(counts(samples(quiet, banks, idle=True, broad=128)), [2395, 2395, 0, 0])
        self.assertEqual(counts(samples(quiet, banks, idle=True, local=(128, 0))), [2392, 0, 520, 0])
        self.assertEqual(counts(samples(quiet, banks, idle=True, local=(128, 128))),
                         [2395, 2395, 535, 535])
