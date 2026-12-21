"""Experiment 96. Compare a steady hold, firmer contact and a small slide."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from lab.baseline import starts, starts_from_log
from lab.centered_retaps import interval, reference_values
from lab.coordinates import GRID, NOISE, THRESHOLD
from lab.grid_recovery import center_contact, score, verify
from lab.held import BEFORE_SECOND, GRID_TAP_DELAY, MOVEMENT_CUES, SECOND_WINDOW
from lab.paths import EXAMPLES
from lab.pause_recovery import project
from lab.peaks import NEIGHBORS, screen_median
from lab.second_contact import BOTTOM


LIFT_CUE = BEFORE_SECOND + SECOND_WINDOW


def footprint(start, frames, center):
    """Median position in cell pitches and summed signal in a fixed five-by-five patch."""
    y, x = divmod(GRID.index(center), 10)
    if not (2 <= x < 8 and 2 <= y < 12):
        raise ValueError("incomplete patch around center")
    cells = [(GRID[10 * j + i], i - x, j - y)
             for j in range(y - 2, y + 3) for i in range(x - 2, x + 3)]
    points = []
    for frame in frames:
        row = reference_values(start, frame)
        floor = screen_median(row) + NOISE
        weights = [(max(0, row[c] - floor), dx, dy) for c, dx, dy in cells]
        total = sum(w for w, _, _ in weights)
        if not total:
            raise ValueError("empty reference patch during hold")
        points.append((sum(w * dx for w, dx, _ in weights) / total,
                       sum(w * dy for w, _, dy in weights) / total, total))
    return tuple(map(median, zip(*points)))


@dataclass(frozen=True)
class Trial:
    dx: float
    dy: float
    signal_ratio: float
    late_dy: float
    late_ratio: float
    held: tuple[int, ...]
    dips: int
    lift: int
    decision: int
    tap: int
    detected: int
    pause: int
    outside: int
    home: int


def neighbor_dip(frame):
    """Before correction, does a neighbor of the reported peak fall by at least 180?"""
    peak = frame.samples[:140].index(frame.screen_peak)
    return min(frame.samples[c] for c in NEIGHBORS[peak]) <= -THRESHOLD


def previous():
    """Check the same feature on known bottom taps and earlier extra reports."""
    for number, name in ((90, "grid-lifts-a4lite"), (94, "distant-lifts-a4lite")):
        for trial, (start, frames) in enumerate(list(starts(name))[1::2], 1):
            _, down = center_contact(start, frames)
            lift = down.index(False)
            if start.decision is not None and start.decision < frames[lift].scan and any(start.rule.shift):
                raise ValueError("unexpected correction before lift")
            reports = [f for f in frames[:lift] if isinstance(f.point, tuple)]
            for label, bottom in (("bottom", True), ("other", False)):
                selected = [f for f in reports if (f.point[1] >= BOTTOM) == bottom]
                if selected:
                    yield number, trial, label, sum(map(neighbor_dip, selected)), len(selected)


def analyze(start, frames):
    _, live = verify(start, frames)
    center, down = center_contact(start, frames)
    event = interval(frames)
    if event is None or down != [f.down for f in frames]:
        raise ValueError("expected a center hold, lift and one center retap")
    gap, begin, end = event
    lift = begin - gap
    if lift < LIFT_CUE or begin < LIFT_CUE + GRID_TAP_DELAY:
        raise ValueError("lift or retap before cue")
    x, y, weight = footprint(start, frames[:BEFORE_SECOND], center)
    u, v, later = footprint(start, frames[SECOND_WINDOW:LIFT_CUE], center)
    # The spoken slide cue can take most of the action window. Also
    # measure near the observed lift, excluding its last 16 scans.
    stop = lift - 16
    _, late_y, late_weight = footprint(start, frames[stop - BEFORE_SECOND:stop], center)
    pause = project(frames, start.width)
    if pause.peaks[:lift] != live.peaks[:lift] or min(pause.state, live.state) <= frames[lift - 1].scan:
        raise ValueError("unexpected correction during the hold")
    held = [f for f in frames[:lift] if isinstance(f.point, tuple)]
    dips = sum(map(neighbor_dip, held))
    detected, outside, home = score(live, frames, center, lift, begin, end)
    alternate, extra, bezel = score(pause, frames, center, lift, begin, end)
    if extra or bezel:
        raise ValueError("unexpected pause replay activity outside retap")
    return Trial(u - x, v - y, later / weight, late_y - y, late_weight / weight,
                 tuple(f.scan for f in held), dips, frames[lift].scan, live.state,
                 end - begin, detected, alternate, outside, home)


def trials(path):
    segments = list(starts_from_log(path, expected="distant-movement"))
    if len(segments) != 2 * len(MOVEMENT_CUES):
        raise ValueError("expected a fresh reference for each hold")
    for start, frames in segments[1::2]:
        yield analyze(start, frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path, nargs="?", default=EXAMPLES / "distant-movement-a4lite.log.gz")
    args = parser.parse_args()
    print("Offsets in electrode pitches, right and down positive. Signal is relative to the initial hold.")
    print("Round | cue | dx | dy | signal | late dy | late signal | held reports | dips | lift | decision | "
          "reference | live | pause | outside | Home")
    for i, (cue, t) in enumerate(zip(MOVEMENT_CUES, trials(args.path), strict=True), 1):
        print(i, cue, f"{t.dx:+.2f}", f"{t.dy:+.2f}", f"{t.signal_ratio:.2f}",
              f"{t.late_dy:+.2f}", f"{t.late_ratio:.2f}", len(t.held), t.dips, t.lift,
              t.decision, t.tap, t.detected, t.pause, t.outside, t.home, sep=" | ")
    print("Previous experiments | round | region | dips | reported scans")
    for row in previous():
        print(*row, sep=" | ")


if __name__ == "__main__":
    main()
