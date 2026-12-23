"""Experiment 134. Follow a confirmed contact through a loss of neighbor support."""

from collections import Counter
from functools import partial
from itertools import combinations

from lab import clear_reference, mixed_peaks, mixed_traces
from lab.coordinates import GRID, NOISE, PITCH, centroid
from lab.peaks import NEIGHBORS, local_peaks
from lab.retap_timing import rises
from lab.tracking import assign, distance2


RULES = ("Cluster", "Near", "Broad", "Stable", "Both")


def follow(rule, raw, shifts, anchor, previous, prior, point, label):
    """Only called after ordinary admission failed with two previous contacts."""
    if anchor is None:
        return None
    choices = mixed_peaks.admitted(raw, shifts, anchor, continuation=True)
    peak = mixed_peaks.unique(choices, "Continue")
    if peak is None:
        return None
    levels = [v + s for v, s in zip(raw, shifts, strict=True)]
    other = centroid(levels, peak)
    if assign(previous, [point, other]) != [label, 3 - label]:
        return None
    if distance2(previous[3 - label], other) > (PITCH // 2) ** 2:
        return None
    if rule in ("Broad", "Both"):
        delta = rises(range(140), raw[:140], anchor)
        if sum(delta[c] >= NOISE for c in NEIGHBORS[peak]) < 4:
            return None
    if rule in ("Stable", "Both") and any(
            abs(raw[c] - prior[c]) > NOISE for c in (peak, *NEIGHBORS[peak])):
        return None
    return other


def replay(rows, rule):
    if rule not in RULES:
        raise ValueError("unknown continuation rule")
    continuation = None if rule == "Cluster" else partial(follow, rule)
    return mixed_traces.tracked(rows, reference=clear_reference.Hold("Cluster"),
                                continuation=continuation)


def compare(rows, data):
    """Score all contacts, including the survivor after either finger lifts."""
    prefix = mixed_traces.PREFIX
    paired = [len(local_peaks(row)) == 2 for row in rows]
    original = replay(data, "Cluster")
    for rule in RULES:
        ps = original if rule == "Cluster" else replay(data, rule)
        counts = mixed_traces.score(rows, data, ps)
        for i, (old, new) in enumerate(zip(original, ps, strict=True)):
            j = i - prefix
            if old != new:
                if not (0 < j < len(rows) and paired[j] and old[1:] == new[1:]
                        and old.report[1:] == new.report[1:] and len(old.report[0]) == 1
                        and len(new.report[0]) == 2 and old.report[0][0] in new.report[0]):
                    raise ValueError(f"{rule} changed more than a continuation at sample {j}")
                counts["added"] += 1
            if (0 < j < len(rows) and paired[j - 1] and paired[j]
                    and len(ps[i - 1].report[0]) == 2 and len(new.report[0]) == 1):
                counts["drops"] += 1
        yield rule, counts


def totals():
    result = {rule: Counter() for rule in RULES}
    for _, _, rows, data in mixed_traces.inputs():
        for rule, counts in compare(rows, data):
            result[rule].update(counts)
    return result


def motion():
    rows = next(rows for name, rows in mixed_traces.traces() if name == "motion-touch/342")
    return rows, mixed_traces.footprints(rows)[0]


def lifts():
    """Remove the left finger while the right stays down for four more samples."""
    rows, mask = motion()
    pair = rows[62]  # first sample showing both fingers
    right = tuple(v if c in GRID and GRID.index(c) % 10 >= 5 else 0 for c, v in enumerate(pair))
    for name, profile in (("flat", [768] * 141), ("measured", rows[67])):
        # Use the same cells as experiment 132. Compare a uniform offset
        # with their individual magnitudes on the sixth two-finger sample.
        drop = tuple(-v if c in mask else 0 for c, v in enumerate(profile))
        data = mixed_traces.shifted([pair, right], drop)
        i = mixed_traces.PREFIX + 1
        for size in range(len(mask) + 1):
            for cells in combinations(sorted(mask), size):
                disturbed = tuple(0 if c in cells else v for c, v in enumerate(data[i]))
                yield name, cells, data[:i] + [disturbed] * 3 + data[i:]


def stress():
    """Record every false continuation and check the remaining ID and release."""
    accepted = {rule: set() for rule in RULES}
    for name, cells, data in lifts():
        for rule in RULES:
            ps = replay(data, rule)[mixed_traces.PREFIX:]
            pair, *held, single, up, quiet = ps
            if len(pair.report[0]) != 2 or len(single.report[0]) != 1:
                raise ValueError("expected two fingers then one")
            survivor, = single.report[0]
            if (survivor not in pair.report[0] or any(survivor not in p.report[0] for p in held)
                    or any(p.report[1:] != (False, False) for p in ps)):
                raise ValueError("changed the surviving contact or cancelled tracking")
            if (not all(p.pulse for p in ps[:-1]) or quiet.pulse
                    or up.report[0] or quiet.report[0]):
                raise ValueError("changed release timing")
            if any(len(p.report[0]) == 2 for p in held):
                accepted[rule].add((name, cells))
    return accepted


def delayed():
    """Keep the corner and the disturbance for three samples after cell 57 settles."""
    accepted = {rule: set() for rule in RULES}
    extended = {rule: set() for rule in RULES}
    for case, data in clear_reference.disturbances():
        i = mixed_traces.PREFIX + case[3]
        lingering = list(data[i])
        lingering[57] = 0
        rows = data[:i + 1] + (tuple(lingering),) * 3 + data[i + 1:]
        for rule in RULES:
            ps = replay(rows, rule)
            if len(ps[i].report[0]) == 2:
                accepted[rule].add(case)
            if any(len(p.report[0]) == 2 for p in ps[i + 1:i + 4]):
                extended[rule].add(case)
            if (any(not p.pulse for p in ps[i:i + 5]) or ps[i + 4].report[0]
                    or any(p.pulse for p in ps[i + 5:])):
                raise ValueError("changed delayed-neighbor release")
    return accepted, extended


def audit():
    """Broad and Stable only narrow Near. Check that even Near cannot change a report."""
    counts = Counter()

    def check(*args):
        counts["checks"] += 1
        if follow("Near", *args) is not None:
            raise ValueError("unexpected continuation on a recorded start or delayed disturbance")

    def unchanged(rows):
        return mixed_traces.tracked(rows, reference=clear_reference.Hold("Cluster"),
                                    continuation=check)

    for name, rows in clear_reference.histories():
        ps = unchanged(rows)
        counts["starts"] += 1
        counts["samples"] += len(ps)
        if name.startswith("130/"):
            original = mixed_peaks.replay(rows, "Current")
            counts["added"] += sum(len(a.report[0]) == 1 and len(b.report[0]) == 2
                                   for a, b in zip(original, ps, strict=True))
    for case, data in clear_reference.disturbances():
        ps = unchanged(data)
        counts["disturbances"] += 1
        counts["false pairs"] += len(ps[mixed_traces.PREFIX + case[3]].report[0]) == 2
    return counts


def main():
    cases = stress()
    accepted, extended = delayed()
    print("Rule, pairs, added, drops, false holds (flat / measured), false joins, extended")
    for rule, s in totals().items():
        failures = Counter(name for name, _ in cases[rule])
        print(rule, s["pairs"], s["added"], s["drops"], failures["flat"], failures["measured"],
              len(accepted[rule]), len(extended[rule]))
    print("Combined failures", sorted(cases["Both"]))
    print("Original starts and delayed neighbors", audit())


if __name__ == "__main__":
    main()
