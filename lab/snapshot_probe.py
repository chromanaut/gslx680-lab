"""Experiment 162. Observe the quiet schedule without consuming saved references."""

from lab import margin_probe, reference_age
from lab.distant_probe import grid
from lab.reference_cost import Snapshots
from lab.retap_deficit import Correction
from lab.rise_probe import proposal


def states(rows):
    """Phase, next byte offset, applied shift count and both physical slots."""
    history = Snapshots(3, 0, 6)
    model = Correction(18)
    slots = [None, None]
    target = 0
    for scan, row in enumerate(rows, 17):
        shifts = model.shift
        if model.paused and any(shifts[:140]):
            history.collect(row, shifts)
        # Quiet scans 7, 10, 13, ... copy the row from six scans earlier.
        if history.older is not None:
            phase = -history.age
            if slots[target] != history.older:
                raise ValueError(f"wrong frozen source on scan {scan}")
        elif history.quiet:
            phase = 6 + 3 * len(history.quiet) - history.wait
            if history.wait == 2:
                slots[target] = history.quiet[-1]
                target ^= 1
        else:
            phase = len(history.ring)
            target = 0
        count = sum(bool(s) for s in shifts) if phase else 0
        yield phase, target * 280, count, tuple(slots)
        model.report(scan, row)


def cases():
    """Distinct signed values expose stale, swapped or misaligned packed cells."""
    touch = grid(contact=(140,))
    drop = proposal(grid(), {62: -384, 67: -180})
    prefix = (touch,) + (drop,) * 5
    quiet = tuple(proposal(drop, {c: (i * 17 + c) % 61 - 30 for c in range(140)})
                  for i in range(40))

    # The applied shift at 62 is 366. Set a corrected peak without raw contact.
    def peak(level):
        return proposal(drop, {62: level + 18})

    for length in (6, 7, 9, 10, 11, 12, 13, 31, 32, 33):
        yield f"quiet {length}", prefix + quiet[:length] + (peak(116),) * 26
    for label, event in (("Home", touch), ("screen", grid(contact=(0,))),
                         ("unshifted", proposal(drop, {0: 116})), ("abrupt", peak(180))):
        yield label, prefix + quiet[:15] + (event,) + quiet[:9] + (peak(179),)
    yield "restart", prefix + quiet[:16] + (peak(179), peak(115)) + quiet[:9] + (peak(116),)
    yield "release", prefix + quiet[:13] + (peak(116), peak(180), touch) + quiet[:12]
    # A pause is required even when the same negative pair was corrected.
    yield "ordinary correction", (drop,) * 5 + quiet + (peak(116),)
    yield "raw after freeze", prefix + quiet[:10] + (peak(116), grid(contact=(139,)))
    yield from margin_probe.timing_cases()


def distinct_bank():
    # Stop after two copies, before the repeated last row replaces either.
    yield "distinct grids", dict(cases())["quiet 10"][:14]


def timing_cases():
    for name, rows in margin_probe.timing_cases():
        yield name, rows + (rows[-1],) * 24
    for name, rows in distinct_bank():
        yield name, rows + (rows[-1],) * 2


def recordings():
    for device in ("a4", "a4lite"):
        for kind, name, n, frames in reference_age.captures(device):
            yield f"{device} {kind} {name}/{n}", tuple(f.samples for f in frames)
