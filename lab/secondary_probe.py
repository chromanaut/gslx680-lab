"""Experiment 128. Secondary peak controls for the full-grid simulator."""

from lab import peak_support, rise_probe
from lab.distant_probe import grid
from lab.peaks import NEIGHBORS
from lab.rise_probe import proposal, sequence


def additional():
    center = {62: 284, 67: 64, 72: 64, 66: 32}
    drop = grid(62, 139)
    # Tied winners prefer 62. Swapping the unsupported spike to channel
    # zero instead must veto the entire return, even with a valid center.
    yield "tied weaker", sequence(drop, proposal(drop, center | {139: 284}))
    left = grid(0, 62)
    yield "tied leader", sequence(left, proposal(left, center | {0: 284}))

    # The walk reaches 138 first. Only the lower channel 134 has support.
    drop = grid(62, 134, 138)
    flat = proposal(drop, center | {134: 244, 138: 244, 139: 64, 129: 32})
    yield "flat secondary", sequence(drop, flat, grid(contact=(0, 139)), flat)

    # The only outside witness is exactly 24 above zero. Give all other
    # tests margin so only that witness fails at median +0.5.
    shared = grid(62, 63, 68)

    def split(high):
        changes = {62: 284, 63: 244, 77: 74, 67: 74, 57: 42, 68: 24}
        free = [c for c in range(140) if c not in changes]
        changes.update({c: -1 if i < 70 else high for i, c in enumerate(free)})
        return proposal(shared, changes)

    yield "outside half step", sequence(shared, split(2), shared, split(1))

    # Twelve isolated peaks exhaust the correction budget. Exercise all
    # eleven secondary walks on both rejection and cancellation paths.
    peaks = [10 * row + col for row in (1, 4, 7, 10) for col in (0, 2, 4)]
    full = grid(*peaks)
    spikes = dict.fromkeys(peaks, 244)
    supported = {c: 64 for p in peaks for c in NEIGHBORS[p][:3]}
    first = {c: 64 for c in NEIGHBORS[peaks[0]][:3]}
    yield "twelve peaks", sequence(full, proposal(full, spikes | first), proposal(full, spikes | supported))
    # Strictly decreasing passing limits force a fresh median test each time.
    varying = {c: 75 - i for i, p in enumerate(peaks) for c in NEIGHBORS[p][:3]}
    yield "distinct limits", sequence(full, proposal(full, spikes | varying))


def cases():
    yield from rise_probe.cases()
    yield from peak_support.synthetic()
    yield from additional()
