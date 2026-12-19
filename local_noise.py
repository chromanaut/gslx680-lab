"""Compare per-row noise estimates on verified single-scan samples and fixed test signals."""

from itertools import pairwise
from math import dist, sqrt
from pathlib import Path
from statistics import mean

from common_mode import noise, releases, subtract
from coordinates import GRID
from peaks import local_peaks, quiet_offsets, screen
from view import load

EXAMPLES = Path(__file__).with_name("examples")
METHODS = ("raw", "screen", "positive", "signed", "quiet")


def correct(delta, method):
    """Five consecutive raw channels cover alternate columns of one physical row."""
    if method == "raw":
        return delta
    if method == "screen":
        return subtract(delta)
    if method == "quiet":
        offsets = quiet_offsets(delta)
        return [v - offsets[i // 5] for i, v in enumerate(delta[:140])] + [delta[140]]
    if method not in ("positive", "signed"):
        raise ValueError(method)
    result = []
    for start in range(0, 140, 5):
        group = delta[start:start + 5]
        low, middle = sorted(group)[1:3]
        if method == "positive":
            offset = max(0, (low + middle) // 2)
            result.extend(max(0, v - offset) if v > 0 else v for v in group)
        else:
            offset = round((low + middle) / 2)
            result.extend(v - offset for v in group)
    return result + [delta[140]]


def errors(before, after):
    """Squared distances for one or two points. Strength order can swap during a hold."""
    if len(before) != len(after) or len(before) not in (1, 2):
        raise ValueError("expected matching single contacts or pairs")
    direct = [dist(a, b) ** 2 for a, b in zip(before, after)]
    swapped = [dist(a, b) ** 2 for a, b in zip(before, reversed(after))]
    return min(direct, swapped, key=sum)


def motion(rows, estimates, start, end, count):
    positions = [p for row, (_, p) in zip(rows, estimates, strict=True) if start <= row[0] < end]
    if len(positions) < 2 or any(len(p) != count for p in positions):
        raise ValueError("hold interval must contain uninterrupted contacts")
    return sqrt(mean(v for a, b in pairwise(positions) for v in errors(a, b)))


def replay(rows, holds):
    original = [screen(row[-1]) for row in rows]
    events = releases(rows, original)
    for method in METHODS:
        grids = [correct(row[-1], method) for row in rows]
        changed = [row[1] for row, (_, p), grid in zip(rows, original, grids)
                   if len(local_peaks(grid)) != len(p)]
        weighted = [screen(row[-1], weights=grid) for row, grid in zip(rows, grids)]
        same = releases(rows, weighted) == events
        steps = [motion(rows, weighted, *hold) for hold in holds]
        yield method, changed, same, steps


def signal(points):
    """Add separable triangular profiles at fractional grid indices, clipping at the edges."""
    grid = [0] * 141
    for i, channel in enumerate(GRID):
        row, col = divmod(i, 10)
        for x, y, height in points:
            horizontal = max(0, 1 - abs(x - col) / 1.8)
            vertical = max(0, 1 - abs(y - row) / 1.8)
            grid[channel] += round(height * horizontal * vertical)
    return grid


def inject(clean, idle):
    """Compare with the clean centroid, keeping detection on the original noisy sample."""
    reference = screen(clean)[1]
    squared = {m: [] for m in METHODS}
    missed = 0
    for background in idle:
        d = [v + n for v, n in zip(clean, background, strict=True)]
        if len(local_peaks(d)) != len(reference):
            missed += 1
            continue
        for method in METHODS:
            points = screen(d, weights=correct(d, method))[1]
            squared[method].extend(errors(reference, points))
    if missed == len(idle):
        raise ValueError("no matching samples for this signal")
    return missed, {m: sqrt(mean(values)) for m, values in squared.items()}


def samples(name):
    rows = load(EXAMPLES / f"{name}.log.gz")
    if not rows or any(r[-2] != "C" for r in rows):
        raise ValueError("expected a --coordinates recording")
    return rows


if __name__ == "__main__":
    print("Methods in order:", *METHODS)
    print("Idle: median channel SD / largest absolute screen reading")
    idle = []
    for name in ("common-idle", "two-finger-idle", "local-idle"):
        grids = [r[-1] for r in samples(name)]
        idle.extend(grids)
        print(name, len(grids), end="  ")
        for method in METHODS:
            corrected = [correct(d, method) for d in grids]
            peak = max(abs(v) for d in corrected for v in d[:140])
            print(f"{noise(corrected):.2f}/{peak}", end="  ")
        print()

    print("Scan numbers with changed peak counts if applied before detection")
    print("Home agreement and RMS steps use corrected weights only")
    for name, holds in (
        ("common-touch", [(7, 11, 1)]),
        ("two-finger-touch", [(13, 16, 2), (28, 32, 2), (44, 46, 2)]),
        ("controller", []),
        ("local-touch", [(7, 11, 1), (20, 24, 1), (35, 41, 2)]),
    ):
        print(name, holds)
        for method, changed, same, steps in replay(samples(name), holds):
            print(f"  {method:8} {str(changed):18} Home match {same} ", *(f"{v:.3f}" for v in steps))

    print("Fixed signals: peak-count mismatches and RMS error from clean estimate")
    for name, points in (
        ("light", [(4.2, 6.3, 360)]),
        ("edge", [(0.2, 6.3, 520)]),
        ("pair", [(3.2, 6.3, 600), (6.2, 6.3, 530)]),
        ("close", [(3.1, 6.4, 800), (5.3, 6.2, 650)]),
    ):
        missed, rms = inject(signal(points), idle)
        print(name, f"{missed}/{len(idle)}", *(f"{v:.3f}" for v in rms.values()))
