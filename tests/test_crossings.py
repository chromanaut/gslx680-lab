import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from lab.crossings import CASES, backgrounds, expected_ids, grids, lift_flags, near_tie, render, replay, summarize
from lab.local_noise import samples, signal
from lab.motion import gaussian
from lab.paths import TEMPLATES
from lab.peaks import screen


class CrossingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.noise = list(backgrounds())

    def test_known_identity_is_independent_of_tracker_and_strength(self):
        first = {1: (1, 6), 2: (7, 6)}
        self.assertEqual(expected_ids(first, [(480, 416), (96, 416)]), [2, 1])
        self.assertEqual(expected_ids({2: (4, 6)}, [(288, 416)]), [2])
        self.assertIsNone(expected_ids(first, [(288, 416)]))
        self.assertIsNone(expected_ids(first, [(288, 300), (288, 500)]))

    def test_identical_inputs_can_require_opposite_answers(self):
        for a, b in (("pass through", "reverse"), ("left to middle", "right to middle")):
            for shape in (signal, gaussian):
                left, right = CASES[a], CASES[b]
                inputs = grids(left, shape)
                self.assertEqual(inputs, grids(right, shape))
                for noise in (None, *self.noise):
                    x = replay(left, inputs, noise)
                    y = replay(right, inputs, noise)
                    self.assertEqual([s.ids for s in x], [s.ids for s in y])
                    self.assertNotEqual(x[-1].truth, y[-1].truth)
                    self.assertFalse(x[-1].correct and y[-1].correct)

    def test_skip_intermediate_samples(self):
        path, sparse = CASES["wide"], CASES["endpoints"]
        for shape in (signal, gaussian):
            full = replay(path, grids(path, shape), self.noise[0])
            short = replay(sparse, grids(sparse, shape), self.noise[0])
            self.assertEqual([s.points for s in short], [full[0].points, full[-1].points])
            self.assertTrue(all(s.correct for s in full))
            self.assertFalse(short[-1].correct)
            self.assertIsNotNone(short[-1].ids)

    def test_final_match_does_not_erase_prior_merge(self):
        path = CASES["half-row shift"]
        run = replay(path, grids(path, signal))
        self.assertEqual([len(s.points) for s in run], [2] * 4 + [1] * 5 + [2] * 4)
        self.assertTrue(run[-1].correct)
        self.assertFalse(any(s.correct for s in run[4:9]))

    def test_near_tie_is_independent_of_orientation(self):
        for pair in ([(0, 30), (0, 50)], [(10, 40), (-10, 40)]):
            self.assertTrue(near_tie(pair, (1, 41)))
            self.assertFalse(near_tie(pair, (2, 42)))
        flags = []
        for name in ("two-finger-touch", "local-touch", "motion-touch", "peaks-touch"):
            flags.extend(lift_flags(screen(r[-1])[1] for r in samples(name)))
        self.assertEqual(flags, [False] * 3)

    def test_interactive_replay(self):
        with TemporaryDirectory() as directory:
            out = Path(directory) / "comparison.html"
            render(out)
            with self.assertRaises(FileExistsError):
                render(out)
            before, after = (TEMPLATES / "crossings.html").read_text().split("/*data*/")
            data = json.loads(out.read_text().removeprefix(before).removesuffix(after))
        self.assertEqual(data.keys(), CASES.keys())
        self.assertEqual([s["sample"] for s in data["endpoints"][0][0]], [1, 13])
        self.assertEqual(data["pass through"][0][0][6]["status"], "Two fingers, one peak")
        self.assertFalse(data["pass through"][0][0][-1]["ok"])
        self.assertTrue(data["reverse"][0][0][-1]["ok"])
        clean, noisy = data["left to middle"][0]
        self.assertEqual(clean[-1]["result"][0][-1], "?")
        self.assertEqual(noisy[-1]["result"][0][-1], 2)

    def test_recorded_noise(self):
        self.assertEqual(len(self.noise), 72)
        results = {
            "wide": (0, 144, 144, 0, 0),
            "endpoints": (0, 0, 0, 0, 0),
            "two rows": (0, 144, 144, 0, 0),
            "half-row shift": (144, 0, 68, 0, 0),
            "one row": (144, 0, 74, 0, 0),
            "pass through": (144, 0, 74, 0, 0),
            "reverse": (144, 0, 70, 0, 0),
            "left stays": (0, 144, 144, 0, 0),
            "right stays": (0, 144, 144, 0, 0),
            "left to middle": (0, 7, 7, 131, 144),
            "right to middle": (0, 6, 6, 131, 144),
        }
        self.assertEqual(results.keys(), CASES.keys())
        for name, expected in results.items():
            self.assertEqual(summarize(CASES[name], self.noise), (144, *expected), name)
