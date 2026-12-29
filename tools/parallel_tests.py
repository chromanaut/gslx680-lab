"""Run the lab's unittest discovery suites in parallel, one module per task."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import pickle
from statistics import median
import sys
from time import monotonic
import unittest


def run_suite(suite):
    # Return a complete log so concurrent tracebacks and test names stay together.
    output = StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        result = unittest.TextTestRunner(stream=output, verbosity=2).run(suite)
    return result.testsRun, result.wasSuccessful(), output.getvalue()


def results(suites, jobs):
    with ProcessPoolExecutor(max_workers=jobs) as pool:
        futures = []
        for suite in suites:
            # unittest creates a local class for a module-level SkipTest.
            # Run suites that cannot cross the process boundary here instead.
            try:
                pickle.dumps(suite)
            except (pickle.PicklingError, AttributeError, TypeError):
                yield run_suite(suite)
            else:
                futures.append(pool.submit(run_suite, suite))
        for future in as_completed(futures):
            yield future.result()


def default_jobs():
    # Python 3.13+ accounts for the CPUs available to this process.
    return getattr(os, "process_cpu_count", os.cpu_count)() or 1


def shard_number(value):
    try:
        index, total = map(int, value.split("/"))
        if 1 <= index <= total:
            return index, total
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("expected INDEX/TOTAL with 1 <= INDEX <= TOTAL")


def module_name(suite):
    # Discovery nests classes under modules and may include empty classes.
    for test in suite:
        if isinstance(test, unittest.TestSuite):
            if test.countTestCases():
                return module_name(test)
        else:
            return type(test).__module__
    raise ValueError("expected a nonempty test suite")


def distribute(suites, total, timings):
    """Assign whole suites longest first to the lightest shard. Discovery breaks ties."""
    if total > len(suites):
        raise ValueError("more shards than nonempty suites")
    fallback = median(timings.values()) if timings else 1
    weighted = [(timings.get(module_name(s), fallback), s) for s in suites]
    shards = [[] for _ in range(total)]
    loads = [0] * total
    for weight, suite in sorted(weighted, key=lambda item: -item[0]):
        target = min(range(total), key=loads.__getitem__)
        shards[target].append(suite)
        loads[target] += weight
    return shards


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-j", "--jobs", type=int, default=default_jobs(),
                        help="worker processes (default: one per available CPU)")
    parser.add_argument("--shard", type=shard_number, metavar="INDEX/TOTAL",
                        help="run one balanced group of modules, e.g. 1/3")
    args = parser.parse_args()
    if args.jobs < 1:
        parser.error("jobs must be positive")

    start = monotonic()
    loader = unittest.TestLoader()
    discovered = loader.discover(".")
    if loader.errors:
        raise SystemExit("\n".join(loader.errors))
    # Keep module and class fixtures intact. Discovery also returns empty packages.
    suites = [suite for suite in discovered if suite.countTestCases()]
    if not suites:
        raise SystemExit("No tests discovered")

    if args.shard:
        index, total = args.shard
        timings = json.loads(Path(__file__).with_name("suite_seconds.json").read_text())
        try:
            selected = distribute(suites, total, timings)[index - 1]
        except ValueError as error:
            parser.error(str(error))
        print(f"Shard {index}/{total}: {len(selected)}/{len(suites)} suites "
              f"from {discovered.countTestCases()} tests", flush=True)
        suites = selected

    total = len(suites)
    tests = sum(suite.countTestCases() for suite in suites)
    jobs = min(args.jobs, total)
    print(f"Discovered {tests} tests, using {jobs} workers", flush=True)
    count = failures = 0
    for done, (ran, passed, output) in enumerate(results(suites, jobs), 1):
        count += ran
        failures += not passed
        print(output, end="")
        print(f"Progress {done}/{total} suites complete ({100 * done // total}%) | "
              f"{count}/{tests} tests run | {failures}/{total} suites failed", flush=True)

    print(f"Ran {count} tests in {monotonic() - start:.1f}s, {failures} suites failed")
    return int(failures != 0)


if __name__ == "__main__":
    sys.exit(main())
