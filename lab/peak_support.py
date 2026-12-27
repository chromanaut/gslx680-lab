"""Experiment 127. Compare support for secondary peaks on recovered scans."""

from collections import Counter
from functools import partial

from lab.coordinates import THRESHOLD, centroid
from lab.distant_probe import grid
from lab.ids import RECORDINGS
from lab.local_noise import samples
from lab.peaks import NEIGHBORS, local_peaks, screen
from lab.retap_rises import checks
from lab.retap_timing import rises
from lab.rise_probe import proposal
from lab.rise_tracking import Audit, controls, predictions, recordings
from lab.single_recovery import Single
from lab.tracking import track


RULES = ("All", "One", "Three", "Each", "Separate", "Strict")


def choices(raw, shifts, anchor, levels, *, accept=None, leader_limit=24):
    """The winning peak already passed. Filter the rest before assigning IDs."""
    leader, *others = local_peaks(levels)
    primary = centroid(levels, leader)
    keep = {rule: [primary] for rule in RULES}
    delta = rises(range(140), raw[:140], anchor)
    # A single-cell disturbance can change the median. Check the
    # original admission rule again before scoring weaker peaks.
    neighbors = NEIGHBORS[leader]
    if (not checks(delta[leader], sorted((delta[c] for c in neighbors), reverse=True))[1]
            or not any(not shifts[c] and delta[c] >= leader_limit for c in neighbors)):
        raise ValueError("strongest peak no longer passes the rise check")
    for peak in others:
        if accept is not None and not accept(peak, delta):
            continue
        point = centroid(levels, peak)
        for rule in supported(leader, peak, shifts, delta):
            keep[rule].append(point)
    return keep


def supported(leader, peak, shifts, delta):
    """Which secondary checks pass against this leader and clear reference?"""
    yield "All"
    near = NEIGHBORS[peak]
    ordered = sorted((delta[c] for c in near), reverse=True)
    if not checks(delta[peak], ordered)[1]:
        return
    yield "Three"
    support = {c for c in near if delta[c] >= 24}
    unshifted = {c for c in support if not shifts[c]}
    if not unshifted:
        return
    yield "Each"
    outside = support.difference(NEIGHBORS[leader])
    if outside:
        yield "Separate"
    if unshifted & outside:
        yield "Strict"


def select(rule, *args):
    return choices(*args)[rule]


def compare(rows):
    """Replay each rule with its own ID history through joins and lifts."""
    return {rule: list(predictions(rows, recovered_points=partial(select, rule)))
            for rule in RULES}


def unchanged():
    """Identical peak lists imply identical tracking, Home and release decisions."""
    def agree(raw, shifts, anchor, levels):
        variants = choices(raw, shifts, anchor, levels)
        original = screen(levels)[1]
        if any(points != original for points in variants.values()):
            raise ValueError("changed a recovered contact in an original recording")
        return original

    audit = Audit()
    for _, rows in recordings():
        audit.add(predictions(rows, recovered_points=agree))
    return audit


def synthetic():
    """Relative rises after a paused startup and five stable scans."""
    for name, rows in controls():
        yield name, rows[:9]

    def trial(channels, *changes):
        drop = grid(*channels)
        taps = tuple(proposal(drop, change) for change in changes)
        return (grid(contact=(140,)),) + (drop,) * 5 + taps + (drop, drop)

    center = {62: 284, 67: 64, 72: 64, 66: 32}
    corner = {0: 244, 10: 64, 15: 64, 5: 32}
    top = {139: 260, 134: 64, 124: 64, 129: 32}
    yield "all shifted", trial((62, 0, 10, 15, 5), center | corner)
    # 62 and 63 share three neighbors. Channel 68 lies outside the leader's patch.
    shared = {62: 284, 63: 244, 77: 64, 67: 64, 57: 32}
    yield "shared", trial((62, 63), shared)
    yield "below 24", trial((62, 63, 68), shared | {68: 23})
    yield "separate", trial((62, 63, 68), shared | {68: 24})
    yield "swapped", trial((62, 0), center | corner, center | corner | {0: 304, 140: 300}, center)
    yield "skip second", trial((0, 62, 139), center | {0: 270} | top)
    yield "three supported", trial((0, 62, 139), corner | center | top)
    yield "stronger spike", trial((62, 0), center | {0: 300})
    # The center is equidistant from both previous contacts. Cancel, then restart.
    pair = {61: 270, 75: 64, 71: 64, 65: 32, 63: 260, 73: 64, 78: 64, 68: 32}
    yield "ambiguous lift", trial((61, 62, 63), pair, center, center)


def masked(row):
    """One synthetic return with a recorded two-finger shape and a fresh baseline."""
    channels = [c for c, value in enumerate(row[:140]) if value >= THRESHOLD]
    if not 2 <= len(channels) <= 12:
        raise ValueError("pair outside the correction budget")
    drop = tuple(-768 if c in channels else 0 for c in range(141))
    tap = tuple(x + y for x, y in zip(drop, row, strict=True))
    if max(tap[:140]) >= THRESHOLD:
        raise ValueError("expected a raw-clear return")
    return (grid(contact=(140,)),) + (drop,) * 5 + (tap, drop)


def pairs():
    """Exercise the original time series and the same pair shapes under masking."""
    for name in RECORDINGS:
        rows = [s[-1] for s in samples(name)]
        counts = Counter()
        points = [screen(row)[1] for row in rows]
        for row, pair, ids, frame in zip(rows, points, track(points), predictions(rows), strict=True):
            expected = [] if ids is None else sorted(zip(ids, pair, strict=True))
            if frame.report != (expected, row[140] >= THRESHOLD, ids is None):
                raise ValueError(f"{name}: ordinary tracking changed")
            if frame.extra or any(frame.shifts):
                raise ValueError(f"{name}: expected ordinary raw gestures")
            counts["raw"] += 1
            if len(frame.report[0]) != 2:
                continue
            counts["pairs"] += 1
            trials = compare(masked(row))
            if not trials["All"][6].extra:
                counts["rejected"] += 1
            for rule, frames in trials.items():
                counts[rule] += len(frames[6].report[0]) == 2
        yield name, counts


def spikes(rows):
    """Probe one recovered decision at a time. Never feed changes into history."""
    model = Single(tuple(range(141)), 16)
    for scan, row in enumerate(rows, 17):
        applied = model.shift
        result = model.report(scan, row)
        if not result.screen or result.ordinary:
            continue
        levels = [x + y for x, y in zip(row, applied, strict=True)]
        leader = local_peaks(levels)[0]
        for c in range(140):
            if applied[c] or c == leader or c in NEIGHBORS[leader]:
                continue
            # Simulate one more corrected cell outside the primary
            # centroid. A stable -384 gives +320 after the 64 margin.
            raw, shifts, anchor, corrected = map(list, (row, applied, model.reference.anchor, levels))
            anchor[c], shifts[c], raw[c], corrected[c] = -384, 320, -140, THRESHOLD
            variants = choices(raw, shifts, anchor, corrected)
            if variants["One"] != [result.position]:
                raise ValueError("changed the primary point")
            yield scan, c, variants


def main():
    print("Original recordings", unchanged())
    print("Screen contacts on scan 23 (X means cancellation)", *RULES)
    for name, rows in synthetic():
        trials = compare(rows)
        print(name, *("X" if fs[6].report[2] else len(fs[6].report[0]) for fs in trials.values()))
    print("Original scans, pairs, rejected returns, retained pairs", *RULES)
    total = Counter()
    for name, counts in pairs():
        print(name, *(counts[key] for key in ("raw", "pairs", "rejected", *RULES)))
        total.update(counts)
    print("Total", *(total[key] for key in ("raw", "pairs", "rejected", *RULES)))
    false = Counter()
    for name, rows in recordings():
        for scan, c, variants in spikes(rows):
            false["trials"] += 1
            false.update(rule for rule, points in variants.items() if len(points) > 1)
            if len(variants["Each"]) > 1:
                print("Shared support", name, "scan", scan, "channel", c)
    print("Injected spikes", false["trials"], *(false[rule] for rule in RULES))


if __name__ == "__main__":
    main()
