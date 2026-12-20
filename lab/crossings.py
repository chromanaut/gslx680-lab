"""Stress the offline two-finger tracker against known synthetic paths."""

import argparse
from dataclasses import dataclass
from itertools import pairwise
import json
from pathlib import Path

from lab.coordinates import PITCH
from lab.local_noise import samples, signal
from lab.motion import IDLE, gaussian
from lab.paths import TEMPLATES
from lab.peaks import screen
from lab.tracking import distance2, track


# Each frame maps physical finger identity to a center in grid indices.
LENGTH = 13


def crossing(gap, row=6, *, reverse=False, endpoints=False):
    """Finger 1 starts on the left. Both move half a cell per sample."""
    frames = {}
    indices = (0, LENGTH - 1) if endpoints else range(LENGTH)
    for i in indices:
        x = 1.5 + i / 2
        if reverse and i > LENGTH // 2:
            x = 9 - x
        frames[i] = {1: (x, row - gap / 2), 2: (9 - x, row + gap / 2)}
    return frames


def lift(survivor, x):
    return {0: {1: (2, 6), 2: (6, 6)}, 1: {survivor: (x, 6)}}


CASES = {
    "wide": crossing(4),
    "endpoints": crossing(4, endpoints=True),
    "two rows": crossing(2),
    "half-row shift": crossing(2, 6.5),
    "one row": crossing(1),
    "pass through": crossing(0),
    "reverse": crossing(0, reverse=True),
    "left stays": lift(1, 2),
    "right stays": lift(2, 6),
    "left to middle": lift(1, 4),
    "right to middle": lift(2, 4),
}


def backgrounds():
    """Use disjoint windows within each log. Reuse each window across cases."""
    for name in (*IDLE, "peaks-idle"):
        rows = samples(name)
        for start in range(0, len(rows) - LENGTH + 1, LENGTH):
            yield [row[-1] for row in rows[start:start + LENGTH]]


def grids(path, footprint):
    return [footprint([(x, y, 600) for x, y in frame.values()]) for frame in path.values()]


def expected_ids(frame, points):
    """Match observations to the specified centers using only this sample."""
    if len(frame) != len(points):
        return None
    if len(frame) == 1:
        return list(frame)
    a, b = [((x + .5) * PITCH, (y + .5) * PITCH) for x, y in frame.values()]
    first, second = points
    direct = distance2(first, a) + distance2(second, b)
    swapped = distance2(first, b) + distance2(second, a)
    if direct == swapped:
        return None
    return list(frame) if direct < swapped else list(reversed(frame))


@dataclass(frozen=True)
class Sample:
    points: list
    ids: list | None
    truth: list | None

    @property
    def correct(self):
        return self.truth is not None and self.ids == self.truth


def replay(path, clean, noise=None):
    # Sample indices keep the same noise at the endpoints when skipping the middle.
    if noise is None:
        frames = clean
    else:
        frames = [[v + n for v, n in zip(grid, noise[i], strict=True)]
                  for i, grid in zip(path, clean, strict=True)]
    positions = [screen(grid)[1] for grid in frames]
    return [Sample(points, ids, expected_ids(frame, points))
            for frame, points, ids in zip(path.values(), positions, track(positions), strict=True)]


def near_tie(pair, point, margin=1):
    """Is the survivor within margin sensor units of the perpendicular bisector?"""
    a, b = pair
    diff = distance2(a, point) - distance2(b, point)
    return diff ** 2 <= 4 * margin ** 2 * distance2(a, b)


def lift_flags(frames):
    """Screen the observed pair-to-single transitions without changing IDs."""
    return [near_tie(before, after[0]) for before, after in pairwise(frames)
            if len(before) == 2 and len(after) == 1]


def summarize(path, windows):
    runs = []
    for footprint in (signal, gaussian):
        clean = grids(path, footprint)
        runs.extend(replay(path, clean, bg) for bg in windows)

    def merged_pair(run):
        return any(len(frame) == 2 and len(s.points) == 1
                   for frame, s in zip(path.values(), run, strict=True))

    merged = sum(map(merged_pair, runs))
    continuous = sum(all(s.correct for s in run) for run in runs)
    final = sum(run[-1].correct for run in runs)
    unresolved = sum(run[-1].ids is None for run in runs)
    flagged = sum(any(lift_flags(s.points for s in run)) for run in runs)
    return len(runs), merged, continuous, final, unresolved, flagged


def diagram(path, clean, noise):
    frames = []
    for (i, frame), s in zip(path.items(), replay(path, clean, noise), strict=True):
        truth = [(x + .5, y + .5, k) for k, (x, y) in frame.items()]
        result = [(x / PITCH, y / PITCH, s.ids[j] if s.ids else "?")
                  for j, (x, y) in enumerate(s.points)]
        if len(frame) != len(result):
            status = "Two fingers, one peak" if len(frame) == 2 and len(result) == 1 else "Peak count differs"
        elif s.ids is None:
            status = "Unresolved ID"
        elif s.truth is None:
            status = "Ambiguous position"
        else:
            status = "IDs match" if s.correct else "ID mismatch"
        frames.append(dict(sample=i + 1, truth=truth, result=result, status=status, ok=s.correct))
    return frames


def render(out):
    # One of the Lite windows where the exact midpoint tie breaks.
    noise = [r[-1] for r in samples("two-finger-idle")[117:130]]
    cases = {name: [[diagram(path, grids(path, shape), bg) for bg in (None, noise)]
                    for shape in (signal, gaussian)] for name, path in CASES.items()}
    template = (TEMPLATES / "crossings.html").read_text()
    with out.open("x") as f:
        f.write(template.replace("/*data*/", json.dumps(cases, separators=(",", ":"))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--html", type=Path, help="write a new interactive comparison")
    args = parser.parse_args()
    if args.html:
        render(args.html)
    windows = list(backgrounds())
    print("Case              Runs  Merged  Correct throughout  Correct end  No end ID  Near tie")
    for name, path in CASES.items():
        total, merged, continuous, final, unresolved, flagged = summarize(path, windows)
        print(f"{name:17} {total:4} {merged:7} {continuous:19} {final:12} {unresolved:10} {flagged:9}")
    for name in ("two-finger-touch", "local-touch", "motion-touch", "peaks-touch"):
        flags = lift_flags(screen(r[-1])[1] for r in samples(name))
        print(f"{name}: {sum(flags)} near ties in {len(flags)} pair-to-single transitions")
