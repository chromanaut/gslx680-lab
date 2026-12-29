"""Experiment 91. Fixed complete grids for the distant-recovery controller."""

from functools import lru_cache
import struct

from lab.paths import EXAMPLES


def grid(*drops, contact=()):
    row = [0] * 141
    for c in drops:
        row[c] = -384
    for c in contact:
        row[c] = 300
    return tuple(row)


@lru_cache(maxsize=1)
def missed():
    # Compress the gaps in experiment 90 round 6, retaining the full tap
    # and the original lift, decision and follow-up scans.
    from lab.baseline import starts_from_log

    path = EXAMPLES / "grid-lifts-a4lite.log.gz"
    _, frames = list(starts_from_log(path, expected="grid-lifts"))[-1]
    scans = (188, 194, 383, *range(384, 391), *range(629, 633))
    return tuple(frames[i - 17].samples for i in scans)


def cases():
    yield "Lite retap", missed()
    # Cover the padded corners, interleaving and a non-winning active cell.
    # 1 is just outside the neighborhood of 0, but adjacent to 5.
    edge = list(grid(contact=(0, 5, 139)))
    edge[5] = 180
    yield "neighbors", (tuple(edge),) + (grid(0, 5, 1, 15, 11, 134, 124, 129, 62, 67, 140),) * 13

    # Two pulses, four quiet samples apart. Both exclusions must survive.
    drop = grid(0, 139, 62, 67)
    late = grid(0, 139, 62, 67, 72, 140)
    yield "restart", (grid(contact=(0,)),) + (drop,) * 4 + (grid(contact=(139,)), drop) + (late,) * 7
    yield "Home closes", (grid(contact=(0, 140)),) + (drop,) * 13
    yield "Home alone", (grid(140),) * 14
    # Count all proposals before excluding 0 and its neighbors.
    wide = grid(*range(13))
    yield "overflow", (grid(contact=(0,)),) + (wide,) * 13
    yield "late overflow", (grid(contact=(0,)), grid(8, 9)) + (wide,) * 12
    yield "dense", (grid(contact=range(140)),) + (drop,) * 13


def input_pages(fixtures=cases):
    """Each reset selects a fixed 32-page bank below the detector at 0x2000."""
    pages = []
    for name, rows in fixtures():
        if len(rows) != 14:
            raise ValueError(f"expected fourteen scans for {name}")
        data = b"".join(struct.pack("<142h", *row, 0) for row in rows)
        for i in range(0, len(data), 128):
            pages.append(bytes([32 + i // 128]) + data[i:i + 128].ljust(128, b"\0"))
    return b"".join(pages)


def fixed_trials(read, cue, *, fixtures=cases, tag="t", first="A"):
    from lab.held import Start, read_frame

    for index, (name, expected) in enumerate(fixtures()):
        start = Start(read("\x0a" + chr(ord(first) + index)), tag=tag)
        frames = []
        for row in expected:
            frame = read_frame(start, read)
            if frame.samples != row:
                raise ValueError(f"{name} input mismatch on scan {frame.scan}")
            frames.append(frame)
        shifts = sum(bool(v) for v in start.rule.shift)
        cue(f"{name}  state {start.rule.state}, {shifts} shifts, min wait {min(f.polls for f in frames)}")
    variant = {"t": "distant", "u": "single", "v": "guarded single"}[tag]
    return f"All fixed grids matched {variant} recovery"
