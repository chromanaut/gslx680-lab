"""Compare every eligible mixed reference in the unmodified recordings."""

import unittest

from lab import clear_reference


class ClearHistoryTests(unittest.TestCase):
    def test_starts(self):
        self.assertEqual(clear_reference.audit(), dict(starts=40, samples=41000, visible=1047, added=428))
