import argparse
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import parallel_tests


def run_tests(*args, **modules):
    """Run the real CLI in an isolated checkout containing just these modules."""
    with TemporaryDirectory() as folder:
        for name, source in modules.items():
            Path(folder, f"{name}.py").write_text(source)
        env = dict(os.environ, PYTHONPATH=str(Path(__file__).resolve().parents[1]))
        return subprocess.run(
            [sys.executable, "-m", "tools.parallel_tests", "-j", "2", *args],
            cwd=folder, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, timeout=30,
        )


class ParallelTests(unittest.TestCase):
    def test_balance_and_new_module(self):
        def suite(name):
            case = type("Case", (unittest.TestCase,), {"__module__": name})
            return unittest.TestSuite([unittest.TestSuite(), unittest.TestSuite([case()])])

        suites = [suite(name) for name in ("new", "small", "large", "medium")]
        weights = {"large": 8, "medium": 4, "small": 1}
        shards = parallel_tests.distribute(suites, 2, weights)
        # A new module gets the median (4), with discovery order breaking ties.
        self.assertEqual(shards, [[suites[2], suites[1]], [suites[0], suites[3]]])

    def test_shards_cover_each_module_once_and_preserve_failures(self):
        source = """
import unittest
class Example(unittest.TestCase):
    def test_one(self):
        self.assertFalse(__name__ == "test_bad")
    def test_two(self):
        pass
"""
        modules = dict.fromkeys(("test_a", "test_b", "test_c", "test_bad", "test_e"), source)
        logs = []
        for i in (1, 2, 3):
            result = run_tests("--shard", f"{i}/3", **modules)
            self.assertIn(f"Shard {i}/3:", result.stdout)
            self.assertEqual(result.returncode, int("test_bad.Example" in result.stdout), result.stdout)
            logs.append([line for line in result.stdout.splitlines() if line.startswith("test_")])
        for name in modules:
            groups = [log for log in logs if any(f"({name}.Example" in line for line in log)]
            self.assertEqual(len(groups), 1)
            for method in ("test_one", "test_two"):
                self.assertEqual(sum(line.startswith(f"{method} ({name}.Example") for line in groups[0]), 1)

    def test_invalid_or_empty_shard(self):
        for value in ("0/3", "4/3", "1/0", "2", "a/b", "1/2/3"):
            with self.subTest(value=value), self.assertRaises(argparse.ArgumentTypeError):
                parallel_tests.shard_number(value)
        result = run_tests("--shard", "1/2", test_a="import unittest\nraise unittest.SkipTest('skip')")
        self.assertIn("more shards than nonempty suites", result.stdout)
        self.assertNotEqual(result.returncode, 0)

    def test_default_jobs_use_available_cpus(self):
        with patch.object(os, "process_cpu_count", create=True) as cpus:
            cpus.return_value = 10
            self.assertEqual(parallel_tests.default_jobs(), 10)
            cpus.return_value = None
            self.assertEqual(parallel_tests.default_jobs(), 1)

    def test_discovery_and_shared_fixtures(self):
        module = """
import unittest

calls = []

def setUpModule():
    calls.append("setup")

class First(unittest.TestCase):
    def test_one(self):
        self.assertEqual(calls, ["setup"])
        calls.append("one")

class Second(unittest.TestCase):
    def test_two(self):
        self.assertEqual(calls, ["setup", "one"])
"""
        result = run_tests(test_a=module, test_b=module)
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("Discovered 4 tests, using 2 workers", result.stdout)
        self.assertIn("Ran 4 tests", result.stdout)
        progress = [s for s in result.stdout.splitlines() if s.startswith("Progress ")]
        self.assertEqual(progress, [
            "Progress 1/2 suites complete (50%) | 2/4 tests run | 0/2 suites failed",
            "Progress 2/2 suites complete (100%) | 4/4 tests run | 0/2 suites failed",
        ])
        self.assertEqual(result.stdout.count("test_one ("), 2)
        self.assertEqual(result.stdout.count("test_two ("), 2)

    def test_failure_keeps_other_results_and_traceback(self):
        result = run_tests(test_bad="""
import unittest
class Bad(unittest.TestCase):
    def test_bad(self):
        self.fail("deliberate failure")
""", test_ok="""
import unittest
class Good(unittest.TestCase):
    def test_good(self):
        pass
""")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("AssertionError: deliberate failure", result.stdout)
        self.assertIn("test_good (", result.stdout)
        self.assertIn("Ran 2 tests", result.stdout)
        self.assertIn("Progress 2/2 suites complete (100%) | 2/2 tests run | 1/2 suites failed",
                      result.stdout)

    def test_module_skip_does_not_fail_the_worker(self):
        result = run_tests(test_skip='import unittest\nraise unittest.SkipTest("optional tests")')
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("optional tests", result.stdout)
        self.assertIn("skipped=1", result.stdout)

    def test_broken_import_and_empty_discovery_fail(self):
        result = run_tests(test_broken='raise ImportError("missing fixture")')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("missing fixture", result.stdout)
        result = run_tests()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("No tests discovered", result.stdout)
