"""Experiment 163. Check quiet snapshot RAM and count waits on fixed inputs."""

import re
import struct
from statistics import median

from lab import margin_probe, snapshot_probe
from lab.secondary_probe import snapshot


def readback(reply, trace):
    """The bridge returns R only after comparing all 32 input pages."""
    if not re.fullmatch(rf"R( [0-9a-f]{{8}}){{{144 + len(trace)}}}", reply):
        raise ValueError("invalid snapshot readback")
    words = [int(w, 16) for w in reply.split()[1:]]
    phase, offset, count, grids = trace[-1]
    if words[:4] != [phase & 0xffffffff, offset, count, 16 + len(trace)]:
        raise ValueError("snapshot metadata mismatch")
    for slot, grid in enumerate(grids):
        expected = b"\xa5" * 280 if grid is None else struct.pack("<140h", *grid)
        start = 4 + slot * 70
        if struct.pack("<70I", *words[start:start + 70]) != expected:
            raise ValueError(f"snapshot grid {slot} mismatch")
    for scan, (word, state) in enumerate(zip(words[144:], trace, strict=True), 17):
        if word != (state[0] & 0xffffffff):
            raise ValueError(f"snapshot phase mismatch on scan {scan}")


def summary(label, waits):
    return f"{label} {len(waits)} scans, minimum {min(waits)}, median {median(waits):g} polls"


def trials(read, cue):
    from lab.held import Start, read_frame

    copies, other, paired = [], [], []
    for index, (name, rows) in enumerate(snapshot_probe.timing_cases()):
        trace = list(snapshot_probe.states(rows))
        expected = list(margin_probe.predictions(rows))
        start = Start(read("\x0a" + chr(ord("T") + index)), tag="q")
        waits = []
        for row, prediction in zip(rows, expected, strict=True):
            frame = read_frame(start, read)
            if frame.samples != row or frame.snapshot != snapshot(frame.scan, prediction):
                raise ValueError(f"{name} input, tracking or pulse mismatch on scan {frame.scan}")
            waits.append(frame.polls)
        readback(read(")"), trace)
        for i, ((phase, *_), polls) in enumerate(zip(trace, waits, strict=True)):
            if phase in (7, 10):
                copies.append(polls)
                # Compare adjacent quiet scans with identical input, excluding
                # the final scan and any change of grid or collection state.
                if i + 1 < len(rows) and rows[i] == rows[i + 1] and trace[i + 1][0] == phase + 1:
                    paired.append(waits[i + 1] - polls)
            else:
                other.append(polls)
        cue(f"{name}  minimum {min(waits)} polls on scan {17 + waits.index(min(waits))}")
    cue(summary("copy", copies))
    cue(summary("non-copy", other))
    cue(f"{len(paired)} identical quiet pairs, median copy cost {median(paired):g} polls "
        f"(range {min(paired)} to {max(paired)})")
    return "All snapshot timing grids, phases and saved slots matched"
