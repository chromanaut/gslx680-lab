"""Experiment 143. Check proposed second contacts against prior reports."""

from collections import Counter
from functools import partial

from lab import clear_history, clear_reference, mixed_peaks, mixed_traces, slow_lifts
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.coordinates import NOISE, PITCH, centroid
from lab.peaks import NEIGHBORS, local_peaks
from lab.retap_timing import rises
from lab.tracking import distance2


RULES = ("Open", "Prior", "Nearby", "Spread")


def candidate(rule, raw, shifts, anchor, previous):
    """Only narrow Independent. Keep the raw point and joint ID assignment."""
    if anchor is None:
        return None
    peak = mixed_peaks.unique(mixed_peaks.admitted(raw, shifts, anchor), "Independent")
    if peak is None:
        return None
    levels = [x + y for x, y in zip(raw, shifts, strict=True)]
    point = centroid(levels, peak)
    if rule == "Prior":
        return point if previous else None
    if any(distance2(p, point) <= (PITCH // 2) ** 2 for p in previous.values()):
        return point
    if rule == "Spread":
        # Exclude the raw peak and its corrected counterpart, as in Independent.
        leader, = local_peaks(raw)
        patch = {leader, *NEIGHBORS[leader]}
        counterpart, = patch.intersection(local_peaks(levels))
        occupied = patch.union(NEIGHBORS[counterpart])
        delta = rises(range(140), raw[:140], anchor)
        support = [delta[c] for c in NEIGHBORS[peak] if not shifts[c] and c not in occupied]
        if sum(v >= 24 for v in support) >= 2 and max(support) >= NOISE:
            return point
    return None


def replay(rows, rule):
    if rule == "Open":
        return clear_history.replay(rows, "Grow4+pair")
    if rule not in RULES:
        raise ValueError("unknown pair rule")
    return list(slow_lifts.tracked(rows, "Wait", history=clear_history.History(4, True),
                                   mixed_point=partial(candidate, rule)))


def compare(rows):
    """Require identical activity, Home, cancellation, pulses and visible positions."""
    base = clear_history.replay(rows, "Grow4")
    for rule in RULES:
        outputs = replay(rows, rule)
        verify(base, outputs, rule)
        yield rule, outputs


def verify(base, outputs, rule):
    for before, after in zip(base, outputs, strict=True):
        old, new = before.report[0], after.report[0]
        if (before.report[1:] != after.report[1:] or before.pulse != after.pulse
                or bool(old) != bool(new) or not {p for _, p in old} <= {p for _, p in new}):
            raise ValueError(f"{rule} changed an existing contact or pulse")


def bottom():
    """Take eight consecutive samples from the middle of a bottom-only hold."""
    start, frames = list(starts("slow-pairs-a4lite"))[3]
    _, _, tail = clear_history.phases(start, frames)
    rows = [reference_values(start, f) for f in frames[tail]]
    first = (len(rows) - 8) // 2
    samples = [row[:40] for row in rows[first:first + 8]]
    if len(samples) != 8 or any(len(local_peaks(list(row) + [0] * 101)) != 1 for row in samples):
        raise ValueError("expected eight isolated bottom samples")
    return samples


def challenges():
    """Disturb the center at first contact, then beside an established touch."""
    measured = bottom()
    for case, data in clear_reference.disturbances():
        i = mixed_traces.PREFIX + case[3]
        yield "Corner", data, i, i + 1
        for variant in ("Bottom", "Two neighbors"):
            # First show the bottom finger alone. Keep the center disturbance
            # for six scans, removing its neighbor support after three.
            body = []
            for j, sample in enumerate(measured):
                row = list(data[i])
                if j == 0:
                    row = list(data[i - 1])
                elif j == 7:
                    row = list(data[-1])
                row[:40] = sample
                if 1 <= j <= 3 and variant == "Two neighbors":
                    row[56] = row[57]
                if 4 <= j <= 6:
                    row[57] = 0
                body.append(tuple(row))
            yield variant, list(data[:i]) + body + [data[-1]] * 2, i, i + len(body)


def stress(*, cases=challenges, model=compare, tail=4, score_early=False):
    totals = {}
    for variant, data, start, end in cases():
        for rule, outputs in model(data):
            counts = totals.setdefault((variant, rule), Counter())
            early = any(o.pulse for o in outputs[mixed_traces.PREFIX:start])
            if early and not score_early:
                raise ValueError("contact before the visible finger")
            if (not all(o.report[0] for o in outputs[start:end])
                    or outputs[end].report[0] or not outputs[end].pulse
                    or any(o.pulse for o in outputs[end + 1:])):
                raise ValueError("changed final release")
            pairs = [len(o.report[0]) == 2 for o in outputs[start:end]]
            counts["cases"] += 1
            counts["false"] += any(pairs)
            if score_early:
                counts["early"] += early
                counts["false_after_early"] += early and any(pairs)
            counts["scans"] += sum(pairs)
            counts["lingering"] += any(pairs[tail:])
            ids = [max(o.report[0], key=lambda p: p[1][1])[0] for o in outputs[start:end]]
            counts["switches"] += len(set(ids)) > 1
    return totals


if __name__ == "__main__":
    for key, counts in stress().items():
        print(*key, dict(counts))
