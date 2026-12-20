"""Measure complete scan intervals, reports and GPIO9 edges on the A4 and Lite."""

import argparse
from collections import defaultdict
import gzip
from itertools import repeat
from pathlib import Path
import re
from statistics import median
import struct

from lab import dual, multi
from lab.coordinates import THRESHOLD, centroid
from lab.peaks import local_peaks
from lab.recovery import Recovery
from lab.tracking import assign


COUNT = 6 + 8 * 16


def grids():
    # Two channels drop on scan 65. Channel 62 settles one scan later.
    first = [0] * 141
    first[63] = first[140] = -384
    second = first.copy()
    second[62] = -384
    yield first
    yield second
    inputs = dual.fixtures()
    # Fill the detector's entire queue, with and without two stronger peaks.
    inputs[12] = [400] * 140 + [0]
    inputs[11] = inputs[12].copy()
    inputs[11][62], inputs[11][93] = 650, 700
    inputs[15] = [0] * 141  # the second clear scan must be silent
    for grid in inputs:
        # Only a working five-scan recovery and follow-up restore these inputs.
        for ch in (62, 63, 140):
            grid[ch] -= 320
        yield grid


def input_pages(inputs=None):
    if inputs is None:
        inputs = grids()
    data = b"".join(struct.pack("<142h", *grid, 0) for grid in inputs)
    if len(data) != 18 * 284:
        raise ValueError("unexpected combined grid data")
    # End just below the peak detector's grid at 0x2000.
    return b"".join(bytes([24 + i // 128]) + data[i:i+128].ljust(128, b"\0")
                    for i in range(0, len(data), 128))


def reference(inputs=None):
    inputs = list(grids() if inputs is None else inputs)
    correction = Recovery(141, stable=5, window=1024, join=True, bezel=140)
    previous = {}
    for scan in range(65, 65 + COUNT):
        index = 0 if scan == 65 else 1 if scan < 71 else 2 + (scan - 71) % 16
        raw = inputs[index]
        delta = [v + d for v, d in zip(raw, correction.shift, strict=True)]
        correction.step(scan, raw)
        status = correction.state << 16 | max(0, max(delta[:140]))
        channels = local_peaks(delta)
        points = [centroid(delta, i) for i in channels]
        home = delta[140] >= THRESHOLD
        ids = assign(previous, points)
        previous = {} if ids is None else dict(zip(ids, points, strict=True))
        report = sorted(previous.items()), home, ids is None
        packed = len(channels) << 16
        for i, channel in enumerate(channels[:2]):
            packed |= (255 - channel) << (8 - i * 8)
        a, b = ([x << 16 | y for x, y in points[:2]] + [0, 0])[:2]
        yield report, (home << 31) | a, status, packed, a, b


def decode_row(line, row, last, active):
    if not re.fullmatch(r"C(?: [0-9]+){3}(?: [0-9a-f]{8}){13}", line.strip()):
        raise ValueError("invalid combined record")
    fields = line.split()
    end, rise, fall = map(int, fields[1:4])
    words = [int(w, 16) for w in fields[4:]]
    scan, report = multi.decode(words[:6])
    seq, original, status, peaks, left, a, b = words[6:]
    if scan != row or seq != scan or not 0 < left < 65536:
        raise ValueError(f"invalid slot or wait at scan {row}")
    if end <= last:
        raise ValueError("non-increasing read times")
    if active or original:
        if not last < rise < fall <= end:
            raise ValueError(f"missing or misplaced pulse at scan {scan}")
    elif rise or fall:
        raise ValueError(f"unexpected pulse at scan {scan}")
    return end, fall - rise, report, original, status, peaks, 65536 - left, a, b


def verify(mode, lines):
    if mode not in ("idle", "replay"):
        raise ValueError("unknown combined mode")
    fixed = mode == "replay"
    waits = defaultdict(list)
    widths = []
    ends = []
    active = False
    outputs = reference() if fixed else repeat(None, COUNT)
    for scan, (line, expected) in enumerate(zip(lines, outputs, strict=True), 65):
        last = ends[-1] if ends else 0
        end, width, report, original, status, peaks, wait, a, b = decode_row(line, scan, last, active)
        ends.append(end)
        if width:
            widths.append(width)
        if fixed:
            observed = report, original, status, peaks, a, b
            if observed != expected:
                raise ValueError(f"scan {scan} got {observed}, expected {expected}")
        elif report != ([], False, False) or original or status >= THRESHOLD or peaks or a or b:
            raise ValueError(f"unexpected idle activity at scan {scan}")
        contacts, home, cancel = report
        if not fixed:
            phase = "idle"
        elif scan < 71:
            phase = "recovery"
        elif (scan - 71) % 16 == 11:
            phase = "dense pair"
        elif (scan - 71) % 16 == 12:
            phase = "plateau"
        elif cancel:
            phase = "cancel"
        elif not original:
            phase = "release" if active else "clear"
        elif not contacts:
            phase = "Home"
        else:
            phase = str(len(contacts)) + ("+Home" if home else "")
        waits[phase].append(wait)
        active = bool(original)
    return waits, widths, ends


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        waits, widths, ends = verify(log.readline().strip(), log)
    period = (ends[-1] - ends[0]) / (len(ends) - 1)
    result = [f"{len(ends)} scans, {period:.0f} us mean period, {len(widths)} pulses"]
    if widths:
        result.append(f"{median(widths):g} us median pulse width")
    for name, group in waits.items():
        result.append(f"{name:10} {len(group):3} scans  {median(group):7g} median wait polls  {min(group)} minimum")
    return "\n".join(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(replay(parser.parse_args().path))
