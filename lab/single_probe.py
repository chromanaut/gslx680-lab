"""Experiment 124. Fixed grids for the single-history recovery probe."""

from lab.distant_probe import grid, missed


def cases():
    yield "Lite retap", missed()
    touch = grid(contact=(0, 140))
    drop = grid(62, 67, 140)
    late = grid(62, 67, 72, 140)
    # A second contact after four quiet scans must discard all four.
    yield "restart", (grid(contact=(0,)),) + (drop,) * 4 + (grid(contact=(140,)), drop) + (late,) * 7
    # Same inputs after the decision. Only the first case may shift
    # ordinary points or recover Home. Exercise both centroids and IDs.
    pair = grid(contact=(0, 72))
    tail = (touch, pair, grid(), drop)
    yield "ordinary", (drop,) * 10 + tail
    yield "raw after pause", (touch,) + (drop,) * 9 + tail
    yield "Home only", (grid(contact=(140,)),) + (grid(140),) * 13
    wide = grid(*range(12), 140)
    yield "overflow", (touch,) + (wide,) * 13
    yield "late overflow", (touch, grid(0, 1)) + (wide,) * 12
    # A corrected peak of exactly 180 suppresses the addition of 72.
    # Its raw value is below threshold. No later scan may retry.
    veto = list(grid(67, 72, 140))
    veto[62] = -140
    yield "veto", (touch, drop) + (late,) * 4 + (tuple(veto),) + (late,) * 7
    yield "dense", (grid(contact=range(140)),) + (drop,) * 13
    yield "expiry", (grid(),) * 12 + (touch, grid())


def trials():
    for name, rows in cases():
        # The controller repeats the last input. Observe the real deadline.
        if name == "expiry":
            rows += (rows[-1],) * (1025 - len(rows))
        yield name, rows
