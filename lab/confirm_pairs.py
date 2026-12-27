"""Experiment 144. Confirm a newly recovered second finger on the following scan."""

from functools import partial
from typing import NamedTuple

from lab import clear_history, false_pairs, mixed_peaks, slow_lifts
from lab.coordinates import NOISE, PITCH, centroid
from lab.peaks import NEIGHBORS, local_peaks
from lab.tracking import distance2


RULES = ("Open", "Repeat", "Close", "Tight", "Grow", "Expand")
RADIUS2 = (PITCH // 2) ** 2


class Evidence(NamedTuple):
    point: tuple[int, int]
    peak: int
    level: int
    support: dict[int, int]


def evidence(raw, shifts, anchor):
    """Keep only the unique Independent candidate beside one raw point."""
    if anchor is None:
        return None
    peak = mixed_peaks.unique(mixed_peaks.admitted(raw, shifts, anchor), "Independent")
    if peak is None:
        return None
    levels = [x + y for x, y in zip(raw, shifts, strict=True)]
    support = neighbors(raw, shifts, levels, peak)
    return Evidence(centroid(levels, peak), peak, levels[peak], support)


def neighbors(raw, shifts, levels, peak):
    """Unshifted neighbors outside both footprints of the visible point."""
    leader, = local_peaks(raw)
    patch = {leader, *NEIGHBORS[leader]}
    counterpart, = patch.intersection(local_peaks(levels))
    occupied = patch.union(NEIGHBORS[counterpart])
    return {c: raw[c] for c in NEIGHBORS[peak] if not shifts[c] and c not in occupied}


def proposals(rows, *, measure=evidence, model=None, recovered=None):
    prior = None
    history = clear_history.History(4, True)
    steps = slow_lifts.proposals(rows, "Wait", history=history, model=model, recovered=recovered)
    for reading, points, args in steps:
        current = measure(*args) if args is not None else None
        yield reading, points, (current, prior) if current is not None else None
        # A quiet scan, a raw pair or a rejected peak breaks confirmation.
        prior = current


def confirm(rule, current, prior, previous):
    point = current.point
    # A raw pair can move by more than half a pitch when correction resumes.
    radius2 = PITCH ** 2 if len(previous) == 2 and rule != "Tight" else RADIUS2
    if rule == "Open" or any(distance2(p, point) <= radius2 for p in previous.values()):
        return point
    if prior is None:
        return None
    if rule == "Repeat":
        return point
    if distance2(prior.point, point) > RADIUS2:
        return None
    if rule == "Close":
        return point
    if prior.peak != current.peak or current.level - prior.level < NOISE:
        return None
    if rule in ("Grow", "Tight"):
        return point
    if any(current.support[c] - prior.support[c] >= NOISE
           for c in current.support.keys() & prior.support.keys()):
        return point
    return None


def compare(rows):
    """Share sensor decisions only. Verify old contacts and release pulses."""
    scans = list(proposals(rows))
    base = list(slow_lifts.track(scans))
    for rule in RULES:
        outputs = list(slow_lifts.track(scans, partial(confirm, rule)))
        false_pairs.verify(base, outputs, rule)
        yield rule, outputs


def moving(rows, index):
    """Relocate the middle disturbance three rows up, then return it."""
    # Teach the same offsets at both sites. Only one site is active per scan.
    result = []
    for i, row in enumerate(rows):
        changed = list(row)
        for cell in (56, 57, 62, 67, 72, 77):
            rest = rows[-1][cell]
            changed[cell + 30] = rest
            if i == index:
                changed[cell], changed[cell + 30] = rest, row[cell]
        result.append(tuple(changed))
    return result


def growing(rows, index, *, neighbors):
    """Grow corrected peaks from 180 to 320, with or without neighbor growth."""
    result = list(rows)
    first = list(rows[index])
    for cell in (62, 67, 72, 77):
        if first[cell] == 0:
            first[cell] = -140  # correction of 320 from the initial drop of 384
    result[index] = tuple(first)
    if neighbors:
        for i in (index + 1, index + 2):
            changed = list(rows[i])
            for cell in (56, 57):
                changed[cell] += NOISE
            result[i] = tuple(changed)
    return result


def challenges():
    for name, rows, start, end in false_pairs.challenges():
        yield name, rows, start, end
        if name == "Two neighbors":
            yield "Move", moving(rows, start + 2), start, end
            for neighbors in (False, True):
                data = growing(rows, start + 1, neighbors=neighbors)
                yield "Together" if neighbors else "Ramp", data, start, end


def stress():
    return false_pairs.stress(cases=challenges, model=compare)


if __name__ == "__main__":
    for key, counts in stress().items():
        print(*key, dict(counts))
