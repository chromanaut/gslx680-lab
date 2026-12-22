"""Run the lab's unittest discovery suites in parallel, one module per task."""

import argparse
from concurrent.futures import ProcessPoolExecutor, as_completed
from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import os
import pickle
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("-j", "--jobs", type=int, default=default_jobs(),
                        help="worker processes (default: one per available CPU)")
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

    total = len(suites)
    tests = discovered.countTestCases()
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
