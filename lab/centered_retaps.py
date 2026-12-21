"""Check the recorded neighborhood and compare controller and replayed retaps."""

import argparse
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

from lab.baseline import starts, starts_from_log
from lab.coordinates import THRESHOLD
from lab.peaks import NEIGHBORS
from lab.retap_confirm import replay as checks
from lab.retap_coverage import target
from lab.retap_timing import replay
from lab.short_gap import wide_tap


def reference_values(start, frame):
    """Apply the untouched baseline for this scan's bank to the supplied samples."""
    bank = 0 if (start.index + frame.scan) & 1 else 1
    return [d + offset for d, offset in zip(frame.samples, start.offsets[bank], strict=True)]


def peak_channels(start, frame):
    """Return all tied maxima relative to the matching untouched bank."""
    values = reference_values(start, frame)
    if max(values[:start.width]) != frame.peak:
        raise ValueError("reference peak mismatch")
    return {c for c, v in zip(start.channels[:start.width], values[:start.width], strict=True)
            if v == frame.peak}


def coverage(start, frames):
    """Count visible neighbors at every reference peak, including ties."""
    observed = set(start.channels[:start.width])
    channels = set()
    for frame in frames:
        channels.update(peak_channels(start, frame))
    return {c: len(observed.intersection(NEIGHBORS[c])) for c in sorted(channels)}


def interval(frames):
    groups = [(down, len(list(g))) for down, g in groupby(frames, lambda f: f.down)]
    if [down for down, _ in groups] != [True, False, True, False] or groups[-1][1] < 24:
        return None
    gap = groups[1][1]
    begin = groups[0][1] + gap
    return gap, begin, begin + groups[2][1]


class Sample(NamedTuple):
    scan: int
    samples: tuple[int, ...]


def shorten(frames, remove):
    """Move a recorded tap earlier by whole bank pairs. Never copy actual reports."""
    gap, begin, end = interval(frames)
    if remove <= 0 or remove % 2 or remove >= gap:
        raise ValueError("remove whole pairs and keep a distinct gap")
    rows = [Sample(f.scan, f.samples) for f in frames[:begin - remove]]
    rows.extend(Sample(f.scan - remove, f.samples) for f in frames[begin:])
    return rows, begin - remove, end - remove


def compare(start, frames, *, remove=0):
    event = interval(frames)
    if event is None:
        return "unresolved hold, lift or retap"
    gap, begin, end = event
    neighbors = coverage(start, frames[begin:end])
    if remove:
        frames, begin, end = shorten(frames, remove)
    variants = checks(start, frames)
    timed = replay(start, frames, variants["Five"])["Sustained"]
    reports = {key: variants[key].screen for key in ("Five", "Pair", "Away")}
    reports["Sustained"] = timed.screen
    if not remove:
        reports["controller"] = tuple(f.screen_peak >= THRESHOLD for f in frames)
    totals = []
    for label, active in reports.items():
        hits = sum(active[begin:end])
        outside = sum(active[:begin]) + sum(active[end:])
        totals.append(f"{label} {hits}/{end - begin} ({outside} outside)")
    if not remove:
        totals.append(f"Home {sum(f.home for f in frames)}")
    return (f"gap {gap - remove}, startup {target(start)}, return neighbors {neighbors}, "
            + ", ".join(totals))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?", help="follow-retaps log, plain or gzipped")
    args = parser.parse_args()
    if args.log:
        data = list(starts_from_log(args.log, expected="follow-retaps"))
        for n, (start, frames) in enumerate(data[1::2], 1):
            print(n, compare(start, frames))
        return

    # The six earlier trials also include a separately cued gentle hold.
    for n, (start, frames) in enumerate(list(starts("follow-touch-a4"))[1::2], 1):
        _, end = wide_tap(frames)
        trial = frames[:end + 24]
        print(n, "recorded", compare(start, trial))
        for remove in (2, 4):
            print(n, "simulated", compare(start, trial, remove=remove))


if __name__ == "__main__":
    main()
