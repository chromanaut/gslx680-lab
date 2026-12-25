"""Experiment 154. Exercise the controller's paused lift correction in isolation."""

from functools import partial

from lab import onset_baseline, peak_support, rise_tracking, secondary_probe
from lab.distant_probe import grid
from lab.peaks import NEIGHBORS
from lab.retap_deficit import Correction
from lab.rise_probe import proposal


def predictions(rows):
    # Preserve the secondary probe's return checks and tracking. Later
    # mixed-pair and approach rules exist only in the full offline replay.
    return rise_tracking.predictions(rows, model=Correction(18),
                                     recovered_points=partial(peak_support.select, "Separate"))


def neighborhood(leader):
    # Every other electrode is weak, including adjacent rows and Home.
    return (grid(contact=(140,)),) + (proposal((-116,) * 141, {leader: -64}),) * 5


def cases():
    yield from secondary_probe.cases()
    touch = grid(contact=(140,))
    pair = proposal(grid(), {62: -180, 67: -116})
    yield "ordinary weak", (pair,) * 6
    yield "ordinary Home", (grid(140),) * 6
    yield "paused pair", (touch,) + (pair,) * 5 + (grid(),)
    yield "paused Home and pair", (touch,) + (proposal(pair, {140: -180}),) * 5
    yield "isolated", (touch,) + (proposal(grid(), {62: -180, 63: -116, 67: -115}),) * 6
    yield "one short sample", (touch, proposal(pair, {67: 1})) + (pair,) * 4
    yield "two strong", (touch,) + (proposal(pair, {77: -1536}),) * 5
    yield "limits", (touch, proposal(pair, {67: -64, 66: -181, 62: -64})) + (
        proposal(pair, {66: -116, 72: -1537}),) * 4
    yield "floor", (touch,) + (proposal(grid(), {62: -1536, 67: -179, 66: -1537}),) * 5
    yield "restart weak", (touch,) + (pair,) * 4 + (touch,) + (pair,) * 5
    late = proposal(pair, {77: -180, 66: -179})
    prefix = (touch, pair) + (late,) * 4
    yield "strong join", prefix + (late,) * 2
    yield "below veto", prefix + (proposal(late, {62: 197}), late)
    yield "late veto", prefix + (proposal(late, {62: 198}), late)
    yield "raw veto", prefix + (proposal(late, {0: 180}), late)
    yield "join overflow", (touch, pair) + (proposal(pair, dict.fromkeys(range(11), -180)),) * 6
    wide = proposal(pair, dict.fromkeys((*range(10), 140), -180))
    yield "Home join overflow", (touch, pair) + (wide,) * 6
    yield "last join", (grid(),) * 1017 + prefix + (late,) * 2
    yield "last decision", (grid(),) * 1018 + prefix + (late,)
    yield "too late", (grid(),) * 1019 + (touch,) + (pair,) * 5
    for neighbor in (144, 220):
        yield f"false hold {neighbor}", onset_baseline.burst([grid()] * 21, 1, neighbor=neighbor)
    for leader in range(140):
        yield f"neighborhood {leader}", neighborhood(leader)


def timing_cases():
    """Experiment 155. Fourteen scans per reset, including the decision at 22."""
    touch = grid(contact=(140,))
    weak = dict.fromkeys(range(50, 80), -116)
    dense = proposal(grid(), weak | {62: -180})
    # Force a full three-row retry on each quiet scan without finding a pair.
    isolated = proposal(dense, dict.fromkeys(NEIGHBORS[62], 116))
    yield "retry", (touch,) + (isolated,) * 13
    yield "dense", (touch,) + (dense,) * 13
    corner = neighborhood(139)
    yield "corner", corner + (corner[-1],) * 8

    # The weak neighbor precedes the leader in raw order. A later strong
    # drop cannot join until the sixth quiet scan, and then only once.
    pair = proposal(grid(), {62: -384, 57: -116})
    late = proposal(pair, {77: -180})
    prefix = (touch, pair) + (late,) * 4
    yield "join", prefix + (late,) * 8
    wide = proposal(pair, dict.fromkeys((*range(10), 140), -180))
    yield "overflow", (touch, pair) + (wide,) * 12
    # A supported corrected peak exactly at 180 blocks the pending join.
    tap = proposal(late, {62: 198, 67: 64, 72: 64, 66: 32})
    yield "return", prefix + (tap,) * 6 + (late,) * 2
    # Keep a paired return and the expensive descending-limit control.
    controls = dict(secondary_probe.timing_cases())
    for name in ("separate", "distinct limits"):
        yield name, controls[name]
