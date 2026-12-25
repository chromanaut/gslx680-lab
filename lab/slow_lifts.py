"""Experiment 141. Follow slow approaches through finger IDs and release pulses."""

import argparse
from collections import Counter
from pathlib import Path
from typing import NamedTuple

from lab import live_pairs, peak_support, slow_approach
from lab.baseline import starts_from_log
from lab.centered_retaps import reference_values
from lab.coordinates import centroid
from lab.paths import EXAMPLES
from lab.peaks import screen
from lab.secondary_probe import snapshot
from lab.tracking import assign


class Output(NamedTuple):
    report: tuple[list[tuple[int, tuple[int, int]]], bool, bool]
    pulse: bool
    bridged: bool


def proposals(rows, rule, *, history=None, model=None, recovered=None):
    """Compute screen points and optional mixed inputs before ID assignment."""
    steps = slow_approach.steps(rows, rule, history=history, model=model)
    for reading, raw, shifts, anchor, paused, ordinary in steps:
        points = []
        if reading.screen:
            levels = [x + y for x, y in zip(raw, shifts, strict=True)]
            if reading.bridged:
                # Only one peak qualifies below threshold. Compute its centroid
                # with the usual 64-count floor, even when its peak is below 180.
                peak = max(range(140), key=levels.__getitem__)
                points = [centroid(levels, peak)]
            elif ordinary:
                points = screen(raw if paused else levels)[1]
            elif recovered is not None:
                points = recovered(raw, shifts, anchor, levels)
            else:
                points = peak_support.select("Separate", raw, shifts, anchor, levels)
        mixed = ordinary and paused and len(points) == 1 and any(shifts)
        yield reading, points, (raw, shifts, anchor) if mixed else None


def track(scans, mixed_point=None):
    """Each replay owns its ID history, even when the scan inputs are shared."""
    previous = {}
    active = False
    for reading, points, args in scans:
        ids = assign(previous, points)
        if mixed_point is not None and args is not None and ids:
            other = mixed_point(*args, previous)
            if other is not None:
                pair = [points[0], other]
                matched = assign(previous, pair) if previous else [ids[0], 3 - ids[0]]
                if matched is not None:
                    points, ids = pair, matched
        previous = {} if ids is None else dict(zip(ids, points, strict=True))
        down = bool(points or reading.home)
        report = sorted(previous.items()), reading.home, ids is None
        yield Output(report, active or down, reading.bridged)
        active = down


def tracked(rows, rule, *, history=None, mixed_point=None):
    return track(proposals(rows, rule, history=history), mixed_point)


def compare(frames):
    rows = [f.samples for f in frames]
    columns = {rule: list(tracked(rows, rule)) for rule in slow_approach.RULES}
    for i, frame in enumerate(frames):
        if snapshot(frame.scan, columns["Current"][i]) != frame.snapshot:
            raise ValueError(f"report or pulse mismatch at scan {frame.scan}")
        if any(c[i].report[1] != frame.home for c in columns.values()):
            raise ValueError(f"Home changed at scan {frame.scan}")
    return columns


def region(point):
    # The cued locations are separated vertically, even after one finger lifts.
    return "center" if point[1] < 640 else "bottom"


def score(start, frames, outputs):
    """Score from the return cue. Count missed contacts separately from ID changes."""
    counts = Counter()
    first = {}
    last = {}
    before = {}
    last_ref = set()
    for f, out in zip(frames[live_pairs.RETURN:], outputs[live_pairs.RETURN:], strict=True):
        reference = screen(reference_values(start, f))[1]
        target = {region(p) for p in reference}
        if len(target) != len(reference):
            raise ValueError(f"ambiguous reference at scan {f.scan}")
        points, home, cancel = out.report
        current = {label: region(p) for label, p in points}
        seen = set(current.values())
        for prefix, regions in (("ref_", target), ("", seen)):
            for key in regions:
                first.setdefault(prefix + key, f.scan)
                last[prefix + key] = f.scan
        for key in seen:
            counts[key + "_runs"] += key not in before.values()
        for key in target:
            counts[key] += 1
            counts[key + "_miss"] += key not in seen
        counts["pairs"] += len(target) == 2
        counts["both"] += len(target) == 2 and seen == target
        counts["extra"] += len(points) - len(seen & target)
        counts["switch"] += sum(label in before and before[label] != key
                                for label, key in current.items())
        counts["release"] += bool(before) and not current and not home and not cancel
        counts["pulse"] += out.pulse
        counts["pulse_diff"] += out.pulse != bool(target or last_ref)
        counts["home"] += home
        counts["cancel"] += cancel
        counts["bridge"] += out.bridged
        before, last_ref = current, target
    counts = +counts
    for key in ("center", "bottom"):
        ref = "ref_" + key
        if key in first and ref in first:
            counts[key + "_start"] = first[key] - first[ref]
            counts[key + "_end"] = last[key] - last[ref]
    return counts


def trials(path, mode):
    recordings = iter(starts_from_log(path, expected=mode))
    for n, trial in enumerate(live_pairs.LIFT_ROUNDS[mode], 1):
        _, placement = next(recordings)
        compare(placement)
        start, frames = next(recordings)
        columns = compare(frames)
        yield n, trial, start, frames, columns
    if next(recordings, None):
        raise ValueError("unexpected extra trial")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--singles", type=Path, default=EXAMPLES / "slow-singles-a4lite.log.gz")
    parser.add_argument("--pairs", type=Path, default=EXAMPLES / "slow-pairs-a4lite.log.gz")
    args = parser.parse_args()
    print("Offsets in scans relative to the untouched calibration, positive means later.")
    for path, mode in ((args.singles, "secondary-lifts"), (args.pairs, "secondary-lift-pairs")):
        for n, trial, start, frames, columns in trials(path, mode):
            print(mode, n, trial, "paused", start.rule.paused)
            for rule, outputs in columns.items():
                print(rule, dict(score(start, frames, outputs)))


if __name__ == "__main__":
    main()
