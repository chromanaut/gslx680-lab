"""Separate motion of the estimated point from error relative to a known simulated center."""

from itertools import pairwise
from math import cos, dist, exp, pi, sqrt
from statistics import mean

from lab.common_mode import releases
from lab.coordinates import GRID, NOISE, PITCH, centroid
from lab.local_noise import correct, errors, samples, signal
from lab.peaks import NEIGHBORS, local_peaks, region_count

MODELS = ("raw", "quiet", "blend")
IDLE = ("common-idle", "two-finger-idle", "local-idle", "motion-idle")


def blend(delta, weights, peaks, peak):
    """Blend nearly tied 3 × 3 windows without including another peak in a window."""
    if weights[peak] <= NOISE:
        return centroid(delta, peak)
    centers = [peak]
    for j in NEIGHBORS[peak]:
        if all(p == peak or p not in NEIGHBORS[j] for p in peaks):
            centers.append(j)
    cutoff = max(weights[j] for j in centers) - NOISE
    total = across = down = 0
    for j in centers:
        if weights[j] <= max(NOISE, cutoff):
            continue
        weight = weights[j] - cutoff
        x, y = centroid(weights, j)
        across += x * weight
        down += y * weight
        total += weight
    return round(across / total), round(down / total)


def estimates(delta):
    """All three models use the same raw peaks in the same order."""
    peaks = local_peaks(delta)
    w = correct(delta, "quiet")
    return {
        "raw": [centroid(delta, i) for i in peaks],
        "quiet": [centroid(w if w[i] > NOISE else delta, i) for i in peaks],
        "blend": [blend(delta, w, peaks, i) for i in peaks],
    }


def gaussian(points):
    """An alternate footprint with standard deviation 0.7 cells."""
    grid = [0] * 141
    for i, channel in enumerate(GRID):
        row, col = divmod(i, 10)
        for x, y, height in points:
            radius2 = (col - x) ** 2 + (row - y) ** 2
            grid[channel] += round(height * exp(-radius2 / (2 * 0.7 ** 2)))
    return grid


# Coordinates in grid indices, then peak amplitude. Each path goes out and back.
PATHS = {
    "edge": lambda u: [(4.2 + 4.8 * u, 6.3, 360)],
    "diagonal": lambda u: [(0.2 + 8.5 * u, 0.1 + 12.7 * u, 600)],
    "pinch": lambda u: [(1.1 + 2 * u, 6.4, 800), (7.3 - 2 * u, 6.2, 650)],
    "anchor": lambda u: [(1.2, 6.3, 600), (8.2 - 4 * u, 6.3, 530)],
}


def simulate(rows, path, footprint):
    """Preserve the measured time intervals and the order of the idle samples."""
    start = rows[0][0]
    duration = rows[-1][0] - start
    for row in rows:
        phase = (row[0] - start) / duration
        points = path((1 - cos(2 * pi * phase)) / 2)
        truth = [((x + 0.5) * PITCH, (y + 0.5) * PITCH) for x, y, _ in points]
        clean = footprint(points)
        noisy = [v + n for v, n in zip(clean, row[-1], strict=True)]
        yield truth, estimates(clean), estimates(noisy)


def score(runs):
    """Count failures separately. Compare each model with truth and with its own clean output."""
    position = {m: [] for m in MODELS}
    perturbation = {m: [] for m in MODELS}
    count = missed = 0
    for run in runs:
        for truth, clean, noisy in run:
            count += 1
            if len(truth) != len(clean["raw"]) or len(truth) != len(noisy["raw"]):
                missed += 1
                continue
            for m in MODELS:
                position[m].extend(errors(truth, noisy[m]))
                perturbation[m].extend(errors(clean[m], noisy[m]))
    if missed == count:
        raise ValueError("no matching contacts")
    return count, missed, {m: (sqrt(mean(position[m])), sqrt(mean(perturbation[m])),
                               sqrt(max(perturbation[m]))) for m in MODELS}


def recording(rows):
    """Compare the same peak before and after correction, without assuming a true position."""
    frames = [estimates(row[-1]) for row in rows]
    regions = [region_count(r[-1]) for r in rows]

    def decisions(model):
        return releases(rows, [(n, f[model]) for n, f in zip(regions, frames)])

    original = decisions("raw")
    for m in ("quiet", "blend"):
        if decisions(m) != original:
            raise ValueError(f"{m} changed Home decisions")
    return frames


def anchor(frames, model):
    """Only for the side-by-side gesture. The left finger stays on the left."""
    indices = [i for i, f in enumerate(frames) if len(f[model]) == 2]
    if len(indices) < 2 or indices[-1] - indices[0] + 1 != len(indices):
        raise ValueError("expected one continuous two-finger run")
    pairs = [sorted(frames[i][model]) for i in indices]
    steps = [dist(a[0], b[0]) for a, b in pairwise(pairs)]
    return len(pairs), sqrt(mean(d * d for d in steps)), max(steps), min(dist(*p) for p in pairs)


if __name__ == "__main__":
    for name in ("controller", "common-touch", "two-finger-touch", "local-touch", "motion-touch"):
        print(name)
        frames = recording(samples(name))
        for m in ("quiet", "blend"):
            shifts = [dist(a, b) for f in frames for a, b in zip(f["raw"], f[m], strict=True)]
            print(f"  {m:6} maximum shift {max(shifts):.2f}")
        if name == "motion-touch":
            for m in MODELS:
                n, rms, largest, closest = anchor(frames, m)
                print(f"  {m:6} {n} pairs  left step RMS {rms:.3f}  max {largest:.2f}  closest {closest:.2f}")

    idle = [samples(name) for name in IDLE]
    print("RMS to simulated center / RMS to own clean output / largest change from clean")
    for footprint in (signal, gaussian):
        for name, path in PATHS.items():
            n, missed, scores = score(simulate(rows, path, footprint) for rows in idle)
            print(f"{footprint.__name__} {name}  count mismatches {missed}/{n}")
            for m, values in scores.items():
                print(f"  {m:6}", " / ".join(f"{v:.3f}" for v in values))
