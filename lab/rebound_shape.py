"""Experiment 169. Compare real losses with complete, partial and staggered rebounds."""

import argparse
from collections import Counter
from typing import NamedTuple

from lab import neighbor_baseline, neighbor_gates, onset_baseline
from lab.baseline import starts
from lab.confirmed_retry import Confirmed
from lab.coordinates import NOISE, THRESHOLD
from lab.live_pairs import RETURN
from lab.peaks import NEIGHBORS
from lab.retap_rises import checks
from lab.retap_timing import rises


class Shape(NamedTuple):
    scan: int
    previous: bool
    reported: bool
    peak: int
    raw: tuple[int, ...]
    rise: tuple[float, ...]
    independent: float | None

    @property
    def supported(self):
        """The corrected peak and three-neighbor test, before independent support."""
        return self.peak >= THRESHOLD and checks(self.rise[0], self.rise[1:])[1]

    @property
    def distance(self):
        """Largest absolute departure from startup in these four cells."""
        return max(map(abs, self.raw))


def shapes(rows, first, *, four=False):
    """Measure the current grid before a rejection can replace the reference."""
    model = Confirmed()
    previous = False
    for i, row in enumerate(rows):
        shifts, anchor = model.shift, model.reference.anchor
        if four and i == first and {c for c, v in enumerate(shifts) if v} != set(neighbor_gates.DROP_CELLS):
            raise ValueError("expected four corrected cells before the return")
        report = model.report(i + 17, row)
        if i >= first and not report.ordinary and not report.home:
            leader = max(range(140), key=lambda c: row[c] + shifts[c])
            delta = rises(range(140), row[:140], anchor)
            near = sorted(NEIGHBORS[leader], key=delta.get, reverse=True)
            cells = [leader] + near[:3]
            yield Shape(i + 17, previous, report.screen, row[leader] + shifts[leader],
                        tuple(row[c] for c in cells), tuple(delta[c] for c in cells),
                        max((delta[c] for c in near if not shifts[c]), default=None))
        previous = report.screen


def losses():
    """Gentle hold gaps, missed tap and the first early release before the pair."""
    runs = list(starts("retry-lifts-a4lite"))[1::2]
    for label, index in (("gentle", 0), ("tap", 1), ("lift", 3)):
        _, frames = runs[index]
        for shape in shapes([f.samples for f in frames], RETURN):
            if label == "lift" and shape.scan != 574:
                continue
            if frames[shape.scan - 17].down and not shape.reported:
                yield label, shape


# Reuse the four-cell control, then vary the depth and timing of the return.
# Each entry is the percentage of each cell's drop recovered. Hold the
# final fraction through the rest of the window.
DEPTHS = ((320, 280, 260, 240), (520, 340, 260, 240), (820, 320, 260, 240))
RETURNS = {
    "full": [(100,) * 4],
    "half": [(50,) * 4],
    "three-quarters": [(75,) * 4],
    "peak-first": [(50, 50, 25, 25), (75, 75, 50, 25), (100, 100, 75, 50), (100,) * 4],
    "peak-last": [(25, 50, 50, 50), (50, 75, 75, 75), (75, 100, 100, 100), (100,) * 4],
    "uneven": [(50, 50, 25, 20)],
    "two-step": [(40, 30, 20, 20), (75, 60, 50, 50)],
}


def rebound(window, depths, timing, pulse=(24, 20)):
    rows = neighbor_gates.disturbance(window, pulse, depths=depths)
    steps = RETURNS[timing]
    for i in range(9, len(rows)):
        row = list(rows[i])
        fractions = steps[min(i - 9, len(steps) - 1)]
        for c, d, q in zip(neighbor_gates.DROP_CELLS, depths, fractions, strict=True):
            row[c] -= d * (100 - q) // 100
        rows[i] = tuple(row)
    return rows


def difference(a, b):
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


def distances(real, other):
    """Compare raw levels and rises on the same ranked cells within one scan."""
    raw = difference(real.raw, other.raw)
    rise = difference(real.rise, other.rise)
    return raw, rise, max(raw, rise, abs(real.independent - other.independent), abs(real.peak - other.peak))


def trials(window):
    for depths in DEPTHS:
        for timing in RETURNS:
            yield timing, depths[0], rebound(window, depths, timing)
        # Align the independent rise with the second step instead of the first.
        yield "delayed", depths[0], rebound(window, depths, "two-step", (0, 24))
    for pulse in ((), (20,), (24,), (24, 24)):
        yield "control", pulse, neighbor_gates.disturbance(window, pulse)


def compare(target, shape):
    """Match the previous report state. Separate existing reports from rejected proposals."""
    if not shape.supported or shape.previous != target.previous or shape.independent is None:
        return None
    if shape.reported:
        return "reported"
    limit = 16 if target.previous else 20
    if limit <= shape.independent < 24:
        return "borderline"
    return "other"


def sweep(targets, windows):
    counts = Counter()
    matches = Counter()
    best = {}
    for device, n, window in windows:
        for timing, depth, rows in trials(window):
            counts[timing, "windows"] += 1
            trace = list(shapes(rows, 9, four=True))
            if len(trace) != 12:
                raise ValueError("ordinary contact or Home during synthetic return")
            counts[timing, "active"] += any(s.reported for s in trace)
            counts[timing, "far"] += any(s.reported and s.distance > NOISE for s in trace)
            counts[timing, "negative"] += any(s.reported and max(s.raw) < -NOISE for s in trace)
            relaxed = None
            for i, s in enumerate(trace):
                for target in targets:
                    group = compare(target, s)
                    if not group:
                        continue
                    key = target.scan, group
                    diffs = distances(target, s)
                    if diffs[-1] <= NOISE:
                        matches[key] += 1
                        if group == "borderline":
                            # Earlier decisions can change the reference. Replay the
                            # whole trial before calling this an extra false point.
                            if relaxed is None:
                                relaxed = neighbor_gates.false_contacts(rows, (20, 16), four=True)
                            matches[target.scan, "relaxed"] += i in relaxed
                    if key not in best or diffs[-1] < best[key][0][-1]:
                        best[key] = diffs, timing, device, n, depth, s
    return counts, matches, best


def idle():
    for device in ("a4", "a4lite"):
        for n, window in enumerate(neighbor_baseline.windows(device), 1):
            yield device, n, window


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sweep", action="store_true", help="also inject rebounds over A4 and Lite idle windows")
    args = parser.parse_args()
    missed = list(losses())
    print("Misses by cause before the independent neighbor check")
    for label in ("gentle", "tap", "lift"):
        group = [s for name, s in missed if name == label]
        print(label, len(group), "missed,", sum(s.peak < THRESHOLD for s in group), "below threshold,",
              sum(s.supported for s in group), "passed the rise check")
    for label, shape in missed:
        print(label, shape)
    for depth in (144, 220):
        rows = onset_baseline.burst([(0,) * 141] * 21, 1, neighbor=depth)
        trace = list(shapes(rows, 9))
        print("original", depth, sum(s.reported for s in trace), "reported", trace[0], trace[-1])
    if args.sweep:
        counts, matches, best = sweep([s for _, s in missed if s.supported], idle())
        print("Trials, any false press, any cell outside ±64, all four below −64 during a press")
        for timing in (*RETURNS, "delayed", "control"):
            print(timing, *(counts[timing, key] for key in ("windows", "active", "far", "negative")))
        print("Target, group, scans within 64, closest (raw, rise, overall), source and scan")
        for key, match in sorted(best.items()):
            print(*key, matches[key], *match)
            if key[1] == "borderline":
                print(key[0], "borderline matches reported with 20/16:", matches[key[0], "relaxed"])


if __name__ == "__main__":
    main()
