"""Check the original recordings and initial admission under Experiment 134."""

import unittest

from lab import pair_continuity as pairs


class ContinuityHistoryTests(unittest.TestCase):
    def test_original_inputs(self):
        self.assertEqual(pairs.audit(), {"starts": 40, "samples": 41000, "checks": 1,
                                        "added": 428, "disturbances": 240, "false pairs": 72})
