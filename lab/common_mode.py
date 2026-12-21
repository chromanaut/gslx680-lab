"""Compare screen median subtraction before detection and during centering only."""

import argparse
from itertools import pairwise
from math import dist, sqrt
from pathlib import Path
from statistics import StatisticsError, correlation, mean, median, pstdev

from lab.coordinates import THRESHOLD
from lab.home import HomeButton
from lab.peaks import screen, screen_median
from lab.view import load


def subtract(delta, *, strength=1):
    offset = round(screen_median(delta) * strength)
    return [v - offset for v in delta[:140]] + [delta[140]]


def lag(scans, gap):
    """Use controller scan numbers. The host misses several scans between reads."""
    pairs = [(v, scans[n + gap]) for n, v in scans.items() if n + gap in scans]
    if len(pairs) < 2:
        return len(pairs), None
    try:
        return len(pairs), correlation(*zip(*pairs))
    except StatisticsError:
        return len(pairs), None


def noise(grids):
    return median(map(pstdev, zip(*(d[:140] for d in grids))))


def releases(rows, estimates):
    button = HomeButton()
    events = []
    for row, (_, points) in zip(rows, estimates, strict=True):
        event = button.update(row[1], points[0] if points else None, row[-1][140] >= THRESHOLD)
        if event:
            events.append(event)
    if button.start is not None:
        raise ValueError("recording ended before bezel release")
    return events


def compare(path, idle=False, hold=None):
    rows = load(path)
    if not rows or any(row[-2] != "C" for row in rows):
        raise ValueError("supply a nonempty --coordinates recording")
    print(f"{path}  {len(rows)} samples")
    raw = [row[-1] for row in rows]
    corrected = [subtract(d) for d in raw]
    if idle:
        scans = {row[1]: screen_median(row[-1]) for row in rows}
        for gap in (13, 26):
            count, r = lag(scans, gap)
            value = "undefined" if r is None else f"{r:+.4f}"
            print(f"  {gap} scans apart  {count} pairs  r = {value}")
        if len(rows) > 1:
            elapsed = rows[-1][0] - rows[0][0]
            print(f"  26 scans ≈ {26 * elapsed / (rows[-1][1] - rows[0][1]):.3f} s")
        print(f"  Median channel SD  {noise(raw):.2f} → {noise(corrected):.2f}")

    original = [screen(d) for d in raw]
    full = [screen(d) for d in corrected]
    weighted = [screen(d, weights=w) for d, w in zip(raw, corrected)]
    events = releases(rows, original)
    print("  Home replay", [(e.scan, "cancel" if e.cancelled else "Home") for e in events])
    for label, estimates in (("Raw", original), ("Full", full), ("Weights only", weighted)):
        single = sum(len(p) == 1 for _, p in estimates)
        pairs = sum(len(p) == 2 for _, p in estimates)
        print(f"  {label}  {single} singles  {pairs} pairs")
        if estimates is original:
            continue
        shifts = []
        changed = 0
        for i, ((r, before), (s, after)) in enumerate(zip(original, estimates)):
            changed += r != s
            if len(before) != len(after):
                print(f"    Scan {rows[i][1]}  peaks {len(before)} → {len(after)}  "
                      f"maximum {max(raw[i][:140])} → {max(corrected[i][:140])}")
            else:
                shifts.extend(dist(a, b) for a, b in zip(before, after))
        print(f"    Region count changed in {changed} samples")
        if shifts:
            print(f"    Position shift  median {median(shifts):.2f}  max {max(shifts):.2f}")
        new = releases(rows, estimates)
        print("    Home unchanged" if new == events else f"    Home changed  {new}")

    if hold:
        count, movements = hold_motion(rows, hold, (original, full, weighted))
        print(f"  Hold  {count} steps  RMS movement (raw, full, weights only)")
        print("   ", "  ".join(f"{v:.3f}" for v in movements))


def hold_motion(rows, interval, models):
    """Compare identical adjacent reads and never bridge a missed contact."""
    active = [i for i, row in enumerate(rows) if interval[0] <= row[0] < interval[1]
              and all(len(model[i][1]) == 1 for model in models)]
    steps = [(a, b) for a, b in pairwise(active) if b == a + 1]
    if not steps:
        raise ValueError("hold needs adjacent single-point samples")
    movements = []
    for model in models:
        squared = [dist(model[a][1][0], model[b][1][0]) ** 2 for a, b in steps]
        movements.append(sqrt(mean(squared)))
    return len(steps), movements


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", type=Path, nargs="+")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--idle", action="store_true", help="measure noise on untouched recordings")
    mode.add_argument("--hold", type=float, nargs=2, metavar=("START", "END"), help="hold interval in seconds")
    args = parser.parse_args()
    for path in args.paths:
        compare(path, args.idle, args.hold)
