"""Experiments 128 and 129. Secondary peak controls and fixed timing grids."""

from functools import partial
from statistics import median

from lab import peak_support, rise_probe
from lab.distant_probe import grid
from lab.peaks import NEIGHBORS
from lab.rise_probe import proposal, sequence
from lab.rise_tracking import predictions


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


def timing_cases():
    """Six measured scans between setup and two clear scans per reset."""
    controls = dict(peak_support.synthetic())
    controls.update(additional())
    # The bridge selects these banks in order. Repeat whole sequences
    # so the strength swap, Home and ambiguous lift retain their history.
    for name, length in (
        ("center", 1), ("separate", 1), ("skip second", 1), ("swapped", 3),
        ("ambiguous lift", 3), ("three supported", 1), ("twelve peaks", 2), ("distinct limits", 1),
    ):
        rows = controls[name]
        yield name, rows[:6] + rows[6:6 + length] * (6 // length) + rows[-2:]


def snapshot(scan, expected):
    """Last four verification words, immediately before the next slot."""
    points, home, cancel = expected.report
    positions = [0, 0]
    for finger, (x, y) in points:
        positions[finger - 1] = x << 16 | y
    header = scan << 16 | 0x8000 | cancel << 8 | (len(points) + home)
    return (*positions, header, int(expected.pulse))


def timing_trials(read, cue, *, margin=False):
    from lab.held import Start, read_frame

    if margin:
        from lab.margin_probe import predictions as predict, timing_cases as fixtures
        tag, first = "y", "!"
    else:
        fixtures = timing_cases
        predict = partial(predictions, recovered_points=partial(peak_support.select, "Separate"))
        tag, first = "w", "0"
    for index, (name, rows) in enumerate(fixtures()):
        # Compute the reference before the controller starts filling the ring.
        expected = list(predict(rows))
        start = Start(read("\x0a" + chr(ord(first) + index)), tag=tag)
        waits = []
        for row, prediction in zip(rows, expected, strict=True):
            frame = read_frame(start, read)
            if frame.samples != row:
                raise ValueError(f"{name} input mismatch on scan {frame.scan}")
            if frame.snapshot != snapshot(frame.scan, prediction):
                raise ValueError(f"{name} tracking or pulse mismatch on scan {frame.scan}")
            waits.append(frame.polls)
        if margin:
            shortest = min(waits[5:])  # first eligible decision through the quiet tail
            cue(f"{name}  scan 22 {waits[5]}, scan 23 {waits[6]}, "
                f"minimum from 22 onward {shortest} polls on scan {17 + waits.index(shortest, 5)}")
            continue
        active = waits[6:12]
        cue(f"{name}  active wait {min(active)}–{max(active)} polls, median {median(active):g}, "
            f"release {waits[12]}, clear {waits[13]}")
    return "All margin timing grids matched" if margin else "All secondary peak timing grids matched"
