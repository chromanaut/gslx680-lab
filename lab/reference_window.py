"""Experiment 158. Combine quiet readings before a gradual return after interrupted startup."""

import argparse
from collections import Counter
from itertools import groupby, islice
from math import floor
from statistics import median
from typing import NamedTuple

from lab import reference_age, slow_approach, slow_lifts
from lab.baseline import starts
from lab.live_pairs import RETURN
from lab.onset_baseline import burst
from lab.retap_deficit import Correction


class Window(reference_age.Earlier):
    """Skip the newest quiet rows. Expiry still counts from the oldest row used."""

    def __init__(self, method, width, skip, *, limit=32):
        if method not in ("mean", "median") or width < 1 or skip < 0:
            raise ValueError("invalid reference window")
        super().__init__(width + skip, limit)
        self.method = method
        self.width = width

    def reference(self):
        # Both statistics round down to a signed integer, including negative halves.
        cells = zip(*islice(self.quiet, self.width), strict=True)
        if self.method == "mean":
            return tuple(sum(values) // self.width for values in cells)
        return tuple(floor(median(values)) for values in cells)


def replay(rows, method, width, skip):
    history = Window(method, width, skip)
    scans = slow_lifts.proposals(rows, "Wait", history=history, model=Correction(18))
    return list(slow_lifts.track(scans))


def settings():
    for width in (1, 2, 4, 6, 8, 10, 12):
        yield "mean", width
        if width > 2:  # The median equals the mean at widths one and two.
            yield "median", width


class Coverage(NamedTuple):
    first: int | None
    last: int | None
    hits: int
    early: int
    gaps: int
    late: int
    runs: int


def coverage(frames, outputs):
    """Separate early acquisition, internal reference gaps and delayed release."""
    reference_age.audit(frames, outputs)
    active = [f.scan for f in frames[RETURN:] if f.down]
    seen = [f.scan for f, out in zip(frames[RETURN:], outputs[RETURN:], strict=True) if out.report[0]]
    if not active and seen:
        raise ValueError("unexpected contact on a clear return")
    if not seen:
        return Coverage(None, None, 0, 0, 0, 0, 0)
    early = sum(scan < active[0] for scan in seen)
    late = sum(scan > active[-1] for scan in seen)
    hits = len(set(active).intersection(seen))
    runs = 1 + sum(b != a + 1 for a, b in zip(seen, seen[1:]))
    return Coverage(seen[0], seen[-1], hits, early, len(seen) - hits - early - late, late, runs)


def sweep(frames):
    rows = [f.samples for f in frames]
    for method, width in settings():
        for skip in range(12):
            yield method, width, skip, coverage(frames, replay(rows, method, width, skip))


def controls(device):
    """Compare five median placements, a single reading and a mean with Wait."""
    cases = [("mean", 1, 9), ("mean", 10, 4), *(("median", 10, n) for n in range(2, 7))]
    starts_seen = Counter()
    for kind, name, n, frames in reference_age.captures(device):
        starts_seen[kind] += 1
        rows = [f.samples for f in frames]
        wait = reference_age.replay(rows, 0)
        reference_age.audit(frames, wait)
        baseline = None
        for case in cases:
            outputs = replay(rows, *case)
            counts = reference_age.audit(frames, outputs)
            if kind == "idle" and (counts["active"] or counts["clear"]):
                raise ValueError(f"activity on {name} idle start {n}")
            if outputs != wait:
                if baseline is None:
                    baseline = coverage(frames, wait)
                    target = sum(f.down for f in frames[RETURN:])
                    print(device, name, n, "reference scans", target, "Wait", baseline)
                changes = [f.scan for f, old, new in zip(frames, wait, outputs, strict=True) if old != new]
                print(device, name, n, *case, "changed", len(changes), changes[0], changes[-1],
                      "return", coverage(frames, outputs))
    print(device, "starts", starts_seen)


def first_run(frames, skip):
    """Trace acquisition and the first failure against the accepted median."""
    history = Window("median", 10, skip)
    rows = [f.samples for f in frames]
    steps = slow_approach.steps(rows, "Wait", history=history, model=Correction(18))
    accepted = None
    for i, (frame, step) in enumerate(zip(frames, steps, strict=True)):
        reading, row, shifts, anchor, _, _ = step
        if i < RETURN:
            continue
        level = max(a + b for a, b in zip(row[:140], shifts[:140], strict=True))
        if accepted is None and reading.screen:
            accepted = anchor
            yield frame.scan, level, reference_age.support(row, shifts, accepted)
        elif accepted is not None and not reading.screen:
            yield frame.scan, level, reference_age.support(row, shifts, accepted)
            return


def false_holds(method, width, skip):
    for neighbor in (144, 220):
        rows = burst([(0,) * 141] * 21, 1, neighbor=neighbor)
        yield sum(bool(out.report[0]) for out in replay(rows, method, width, skip)[9:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true", help="compare complete starts with Wait")
    if parser.parse_args().controls:
        for device in ("a4", "a4lite"):
            controls(device)
        return

    frames, normal, clear = [f for _, f in list(starts("margin-lifts-a4"))[1::2]]
    rows = [f.samples for f in frames]
    for label, depth in (("Live", None), ("Wait", 0)):
        print(label, coverage(frames, reference_age.replay(rows, depth)))
    target = sum(f.down for f in frames[RETURN:])
    print("Method, width, hits skipping 0 through 11 newest quiet readings")
    false = Counter()
    for key, group in groupby(sweep(frames), key=lambda result: result[:2]):
        results = list(group)
        print(*key, *(score.hits for _, _, _, score in results))
        for method, width, skip, score in results:
            false[tuple(false_holds(method, width, skip))] += 1
            if score.hits == target:
                print("  full coverage skipping", skip, score)
    print("Settings per pair of false hold lengths", false)
    for name, trial in (("Normal", normal), ("Hands off", clear)):
        outputs = replay([f.samples for f in trial], "median", 10, 4)
        print(name, coverage(trial, outputs))
    print("Trace tuples give scan, corrected peak and four rises")
    for name, trial in (("A4", frames), ("Lite", list(starts("gentle-center-a4lite"))[7][1])):
        for skip in range(2, 7):
            print(name, "median 10 skipping", skip, "start and loss", *first_run(trial, skip))


if __name__ == "__main__":
    main()
