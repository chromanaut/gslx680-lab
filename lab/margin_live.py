"""Experiment 156. Compare lift margins on identical interrupted single-finger starts."""

import argparse
from pathlib import Path

from lab import clear_history, live_pairs, slow_approach, slow_lifts
from lab.baseline import starts_from_log
from lab.coordinates import THRESHOLD
from lab.paths import EXAMPLES
from lab.retap_rises import evidence
from lab.retap_deficit import Correction
from lab.secondary_probe import snapshot


def replay(rows, correction, approach="Current"):
    """Change one decision at a time. Keep the secondary peak and ID rules fixed."""
    history = clear_history.History(4, True) if approach == "Grow4" else None
    scans = slow_lifts.proposals(rows, "Wait" if history is not None else approach,
                                 model=Correction(correction), history=history)
    return list(slow_lifts.track(scans))


def misses(frames, approach="Current"):
    """Split misses on reference-active scans by corrected level and rise."""
    model = Correction(18)
    rows = [f.samples for f in frames]
    prior = None
    below = 0
    rejected = []
    for i, (reading, row, shifts, anchor, _, _) in enumerate(
            slow_approach.steps(rows, approach, model=model)):
        # The rise check uses the anchor from before this scan's update.
        previous, prior = prior, anchor
        if i < live_pairs.RETURN or frames[i].peak < THRESHOLD or reading.screen:
            continue
        raw = dict(enumerate(row[:140]))
        if max(value + shifts[c] for c, value in raw.items()) < THRESHOLD:
            below += 1
        else:
            peak, near = evidence(raw, dict(enumerate(shifts)), previous)
            rejected.append((peak, near[1], near[2]))
    maxima = tuple(max(column) for column in zip(*rejected))
    return below, len(rejected), maxima


def compare(start, frames):
    rows = [f.samples for f in frames]
    columns = {
        "Previous": replay(rows, "Current"),
        "Neighbor64": replay(rows, 64),
        "Neighbor18": replay(rows, 18),
        "Wait64": replay(rows, 64, "Wait"),
        "Wait18": replay(rows, 18, "Wait"),
        "Grow18": replay(rows, 18, "Grow4"),
    }
    actual = columns[{"x": "Previous", "z": "Neighbor18"}[start.tag]]
    for frame, output in zip(frames, actual, strict=True):
        if frame.snapshot != snapshot(frame.scan, output):
            raise ValueError(f"tracking or pulse mismatch at scan {frame.scan}")
    if not start.rule.paused or not any(
            slow_lifts.region(point) == "bottom"
            for output in actual[:live_pairs.RETURN] for _, point in output.report[0]):
        raise ValueError("missing bottom interruption")
    for name, outputs in columns.items():
        previous = False
        for f, output in zip(frames, outputs, strict=True):
            points, home, cancel = output.report
            if home or cancel or output.pulse != bool(previous or points):
                raise ValueError(f"{name} unexpected Home, cancellation or pulse at {f.scan}")
            previous = bool(points)
        if outputs[live_pairs.RETURN - 1].pulse or outputs[-1].pulse:
            raise ValueError(f"{name} expected silence before and after the return")
    return {name: slow_lifts.score(start, frames, outputs) for name, outputs in columns.items()}


def trials(path, mode):
    labels = live_pairs.GENTLE_ROUNDS if mode == "secondary-gentle" else live_pairs.LIFT_ROUNDS[mode]
    runs = list(starts_from_log(path, expected=mode))
    for n, (trial, (start, frames)) in enumerate(zip(labels, runs[1::2], strict=True), 1):
        yield n, trial, compare(start, frames), frames


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", nargs="?", type=Path, help="margin-lifts recording")
    args = parser.parse_args()
    sources = [(args.log, "margin-lifts")] if args.log else [
        (EXAMPLES / "margin-lifts-a4.log.gz", "margin-lifts"),
        (EXAMPLES / "slow-singles-a4lite.log.gz", "secondary-lifts"),
        (EXAMPLES / "gentle-center-a4lite.log.gz", "secondary-gentle"),
    ]
    for path, mode in sources:
        for n, trial, columns, frames in trials(path, mode):
            print(path.name, n, trial)
            if mode == "margin-lifts":
                for approach in ("Current", "Wait"):
                    below, rejected, rises = misses(frames, approach)
                    print(f"  {approach} at 18: {below} below threshold, {rejected} rejected, "
                          f"max rises (peak, second and third neighbors) {rises}")
            for name, c in columns.items():
                print(f"  {name:10} {c['center'] - c['center_miss']}/{c['center']} scans, "
                      f"{c['center_runs']} runs, last offset {c.get('center_end')}, "
                      f"{c['extra']} extra, {c['release']} releases, {c['pulse_diff']} pulse differences")


if __name__ == "__main__":
    main()
