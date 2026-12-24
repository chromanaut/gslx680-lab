"""Experiment 139. Separate late onset, gaps and early release during a hold."""

import argparse
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from statistics import median

from lab import close_holds, live_pairs, peak_support
from lab.bank_replay import rebase
from lab.baseline import starts, starts_from_log
from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD
from lab.peaks import local_peaks, screen_median
from lab.rise_tracking import predictions


# The single-finger rounds of experiment 130 cue a tap, then a long hold.
HOLD = 570


@dataclass(frozen=True)
class Coverage:
    length: int
    reported: int
    late: int | None
    gaps: int
    early: int | None


def coverage(peaks, counts):
    """Score one contiguous reference contact. A complete miss has no endpoints."""
    active, hits = [], []
    for i, (peak, count) in enumerate(zip(peaks, counts, strict=True)):
        if count > 1 or (count and peak < THRESHOLD):
            raise ValueError("unexpected extra report")
        if peak >= THRESHOLD:
            active.append(i)
            if count:
                hits.append(i)
    if not active or active[-1] - active[0] + 1 != len(active):
        raise ValueError("expected one sustained reference contact")
    if not hits:
        return Coverage(len(active), 0, None, 0, None)
    return Coverage(len(active), len(hits), hits[0] - active[0],
                    hits[-1] - hits[0] + 1 - len(hits), active[-1] - hits[-1])


def attenuate(row, quarters):
    """Scale positive screen deviations from each scan's median. Leave Home alone."""
    background = screen_median(row)
    screen = [v - round(max(0, v - background) * (4 - quarters) / 4) for v in row[:140]]
    return screen + [row[140]]


def transfers():
    """Replace the return in experiment 136 with the hold portion of experiment 130."""
    starts_136 = close_holds.rounds()
    for source, (src, frames) in enumerate(list(starts("secondary-pairs-a4lite"))[1:4:2], 1):
        for quarters in (4, 3, 2):
            reference = [attenuate(reference_values(src, f), quarters) for f in frames[HOLD:]]
            if any(len(local_peaks(row)) > 1 for row in reference):
                raise ValueError("unexpected second reference peak")
            peaks = [max(row[:140]) for row in reference]
            for startup, (dst, prefix) in enumerate(starts_136, 1):
                rows = [f.samples for f in prefix[:live_pairs.RETURN]]
                for f, row in zip(frames[HOLD:], reference, strict=True):
                    if (src.index + f.scan - dst.index - 17 - len(rows)) % 2:
                        raise ValueError("mismatched scan banks")
                    rows.append(rebase(row, dst, src.index + f.scan))
                yield (source, quarters, startup), rows, peaks


def score(peaks, reports):
    """Check tracking and release pulses independently of the reference hold."""
    counts = []
    previous = False
    for report in reports:
        points, home, cancel = report.report
        if home or cancel or report.pulse != (previous or bool(points)):
            raise ValueError("unexpected Home, cancellation or pulse")
        counts.append(len(points))
        previous = bool(points)
    if previous:
        raise ValueError("recording ended during contact")
    return coverage(peaks, counts)


def simulate():
    select = partial(peak_support.select, "Separate")
    for key, rows, peaks in transfers():
        reports = list(predictions(rows, recovered_points=select))
        result = score(peaks, reports[live_pairs.RETURN:])
        yield key, median(v for v in peaks if v >= THRESHOLD), result


def recorded(path, *, control=False):
    mode = "secondary-control" if control else "secondary-gentle"
    runs = list(starts_from_log(path, expected=mode))[1::2]
    for n, (pressure, (start, frames)) in enumerate(zip(live_pairs.GENTLE_ROUNDS, runs, strict=True), 1):
        if not control and not start.rule.paused:
            raise ValueError(f"round {n} did not interrupt calibration")
        peaks = [f.peak for f in frames[live_pairs.RETURN:]]
        reports = live_pairs.verify(frames)[live_pairs.RETURN:]
        result = score(peaks, reports)
        yield (n, pressure), median(v for v in peaks if v >= THRESHOLD), result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?", help="full-rate secondary-gentle recording")
    parser.add_argument("--control", action="store_true", help="use the no-bottom-tap recording")
    args = parser.parse_args()
    if args.control and not args.log:
        parser.error("--control requires a recording")
    if args.log:
        print("Recorded round and cue, median peak, coverage in scans")
        cases = recorded(args.log, control=args.control)
    else:
        print("Simulated source, quarters, startup, median peak, coverage in scans")
        cases = simulate()
    for key, peak, result in cases:
        print(key, peak, result)


if __name__ == "__main__":
    main()
