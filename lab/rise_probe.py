"""Experiment 125. Full-grid checks for the guarded single-history controller."""

from lab import single_probe
from lab.distant_probe import grid
from lab.peaks import NEIGHBORS


def sequence(drop, *rows):
    prefix = (grid(contact=(0,)),) + (drop,) * 5
    return prefix + rows + (drop,) * (8 - len(rows))


def proposal(drop, changes):
    row = list(drop)
    for channel, amount in changes.items():
        row[channel] += amount
    return tuple(row)


def corner(channel):
    # All three physical neighbors are needed. Home must not supply one.
    a, b, c = NEIGHBORS[channel][:3]
    drop = grid(channel, a)
    good = {channel: 244, a: 64, b: 64, c: 32}
    weak = proposal(drop, good | {c: 31, 140: 300})
    exact = proposal(drop, good | {140: 300})
    return sequence(drop, weak, drop, exact, exact, drop, proposal(drop, good | {b: 63}))


def peak_boundary(channel):
    """At a corrected peak of 180 isolate peak rises of 63 and 64."""
    a, b, c = NEIGHBORS[channel][-3:]
    drop = grid(channel, a)
    tap = proposal(drop, {channel: 244, a: 64, b: 64, c: 32})
    short = proposal(drop, {channel: 181})
    exact = proposal(drop, {channel: 180})
    return sequence(drop, short, tap, exact, tap, tap)


def additional():
    drop = grid(62, 67, 72, 77)
    full = {62: 244, 67: 64, 72: 64, 77: 32}
    weak = proposal(drop, full | {66: 23})
    good = proposal(drop, full | {66: 24})
    partial = proposal(drop, full | {77: 31})
    # Only a full rise can defer the clear reference, for one scan.
    yield "one retry", sequence(drop, weak, good, good, drop, weak, weak, good)
    yield "partial", sequence(drop, partial, good, drop, good, weak, good)

    # 70 values at -1, 65 at +1 or +2 and five larger rises.
    # The median is 0 or 0.5. The exact second and third rises allow 0.
    def split(high):
        changes = full.copy()
        changes[66] = 24
        free = [c for c in range(140) if c not in changes]
        changes.update({c: -1 if i < 70 else high for i, c in enumerate(free)})
        return proposal(drop, changes)

    yield "half step", sequence(drop, split(2), drop, split(1))
    yield "bottom corner", corner(0)
    yield "top corner", corner(139)

    # A valid extra report during the one-scan follow-up vetoes channel 77.
    early = grid(62, 67)
    late = grid(62, 67, 77)
    tap = proposal(late, {62: 244, 67: 64, 72: 64, 66: 32})
    yield "active follow-up", (grid(contact=(140,)), early) + (late,) * 4 + (tap,) + (late,) * 7


def cases():
    yield from single_probe.cases()
    yield from additional()


def trials():
    yield from single_probe.trials()
    yield from additional()
