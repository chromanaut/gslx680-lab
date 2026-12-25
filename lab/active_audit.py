"""Experiment 153. Audit active contacts after interrupted startup on recorded grids."""

from collections import Counter
from itertools import groupby
from math import ceil, dist
from statistics import mean, median
from typing import NamedTuple

from lab.centered_retaps import reference_values
from lab.drop_coverage import recordings
from lab.mixed_traces import match
from lab.peaks import screen
from lab.retap_deficit import replay
from lab.tracking import assign


RULES = ("Current", 18)


class Timing(NamedTuple):
    samples: int
    runs: int
    late_start: int | None
    early_end: int | None


def returns(reference, outputs):
    """One return is an uninterrupted interval with at least one reference point."""
    for active, group in groupby(range(len(reference)), key=lambda i: bool(reference[i])):
        if not active:
            continue
        indices = list(group)
        hits = [i for i in indices if outputs[i].report[0]]
        runs = sum(i == indices[0] or not outputs[i - 1].report[0] for i in hits)
        timing = Timing(len(hits), runs, hits[0] - indices[0] if hits else None,
                        indices[-1] - hits[-1] if hits else None)
        yield indices[0], len(indices), timing


def align(target, points):
    """Match independently of reported ID and strength order. Reject unsupported reports."""
    labels = match(target, points)
    return {labels[label]: (label, point) for label, point in points}


def audit(reference, current, candidate):
    """Replay starts at calibration. Compare spatially after the initial hold lifts."""
    lift = next((i for i, points in enumerate(reference) if not points), None)
    if not lift:
        raise ValueError("expected an initial hold followed by a lift")
    if current[:lift] != candidate[:lift]:
        raise ValueError("changed startup reports before lift")

    counts = Counter(scans=len(reference), prefix=lift)
    common, added = [], []
    previous = ({}, {})
    target = {}
    for i, (points, old, new) in enumerate(zip(reference, current, candidate, strict=True)):
        for out, column in ((old, current), (new, candidate)):
            reported, home, cancel = out.report
            if home or cancel or len(reported) > len(points):
                raise ValueError(f"unexpected Home, cancellation or extra finger at index {i}")
            if out.pulse != bool(reported or (i and column[i - 1].report[0])):
                raise ValueError(f"incorrect pulse at index {i}")
        if i < lift:
            continue
        labels = assign(target, points)
        if labels is None:
            raise ValueError(f"ambiguous reference at index {i}")
        target = dict(zip(labels, points, strict=True))
        counts["active"] += bool(target)
        counts["contacts"] += len(target)
        counts["pairs"] += len(target) == 2
        counts["pair intervals"] += len(target) == 2 and len(reference[i - 1]) != 2
        before, after = (align(target, out.report[0]) for out in (old, new))
        for rule, prior, now in zip(RULES, previous, (before, after), strict=True):
            counts[rule, "hits"] += len(now)
            counts[rule, "pairs"] += len(now) == 2
            if len(target) == 2 and len(now) < 2:
                if len(reference[i - 1]) != 2:
                    counts[rule, "first pair scan missed"] += 1
                elif i + 1 < len(reference) and len(reference[i + 1]) != 2:
                    counts[rule, "last pair scan missed"] += 1
                else:
                    counts[rule, "interior pair scan missed"] += 1
            counts[rule, "switch"] += sum(prior[k][0] != now[k][0] for k in prior.keys() & now.keys())
            counts[rule, "release"] += bool(prior and not now)
            counts[rule, "early"] += bool(prior and not now and target)
        previous = before, after
        counts["lost"] += len(before.keys() - after.keys())
        for k in after.keys() - before.keys():
            added.append(dist(after[k][1], target[k]))
        for k in before.keys() & after.keys():
            a, b = before[k], after[k]
            counts["id"] += a[0] != b[0]
            common.append((dist(a[1], target[k]), dist(b[1], target[k]), dist(a[1], b[1])))
    if current[-1].pulse or candidate[-1].pulse:
        raise ValueError("missing quiet tail")
    changed = []
    spans = [returns(reference[lift:], col[lift:]) for col in (current, candidate)]
    for (index, length, old), (_, _, new) in zip(*spans, strict=True):
        counts["returns"] += 1
        for rule, timing in zip(RULES, (old, new), strict=True):
            counts[rule, "missed"] += not timing.samples
            counts[rule, "split"] += timing.runs > 1
        if old != new:
            changed.append((index + lift, length, old, new))
    counts["added"] = len(added)
    return counts, common, added, changed


def summary(values):
    if not values:
        return None
    p95 = sorted(values)[ceil(len(values) * .95) - 1]
    return tuple(round(x, 2) for x in (mean(values), median(values), p95, max(values)))


def compare(start, frames):
    rows = [f.samples for f in frames]
    current, candidate = (replay(rows, rule)[2] for rule in RULES)
    reference = [screen(reference_values(start, f))[1] for f in frames]
    return audit(reference, current, candidate)


def run(device):
    totals = Counter()
    shared, gains = [], []
    for kind, name, n, frames, start in recordings(device):
        if kind != "held":
            continue
        counts, common, added, changed = compare(start, frames)
        totals.update(counts)
        totals["starts"] += 1
        shared.extend(common)
        gains.extend(added)
        for index, length, old, new in changed:
            print(device, name, n, "scan", frames[index].scan, "length", length, old, new)
        moved = [d for d in common if d[2]]
        if moved:
            print(device, name, n, "moved", len(moved), "mean distances",
                  *(round(mean(c), 2) for c in zip(*moved)))
    return totals, shared, gains


def report(device, totals, shared, gains):
    print(device, {k: v for k, v in totals.items() if isinstance(k, str)})
    for rule in RULES:
        print(device, rule, {k[1]: v for k, v in totals.items() if isinstance(k, tuple) and k[0] == rule})
    print(device, "added error", summary(gains))
    print(device, "common", len(shared), "errors and movement", *(summary(c) for c in zip(*shared)))
    print(device, "closer", sum(a > b for a, b, _ in shared), "farther", sum(a < b for a, b, _ in shared))


if __name__ == "__main__":
    print("Position summaries use sensor units (mean, median, p95, max)")
    print("Distances compare Current to reference, 18 to reference and Current to 18")
    all_counts = Counter()
    all_common, all_added = [], []
    for device in ("a4", "a4lite"):
        counts, common, added = run(device)
        report(device, counts, common, added)
        all_counts.update(counts)
        all_common.extend(common)
        all_added.extend(added)
    report("Total", all_counts, all_common, all_added)
