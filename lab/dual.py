"""Check both raw centroids against the saved scan, including fixed controller inputs."""

import argparse
import gzip
from pathlib import Path
import re
from statistics import median
import struct

from lab.coordinates import centroid
from lab.paths import EXAMPLES
from lab.reports import decode_peaks, unpack_point


def fixtures():
    """Eight experiment 43 scans followed by eight synthetic boundary cases."""
    path = EXAMPLES / "peaks-touch.log.gz"
    wanted = (85, 497, 647, 1077, 1383, 1739, 2075, 2405)
    saved = {}
    with gzip.open(path, "rt", encoding="ascii") as log:
        for line in log:
            _, record = line.strip().split(" ", 1)
            if int(record.split(" ", 2)[1], 16) in wanted:
                scan, _, delta, _, _ = decode_peaks(record, 0)
                saved[scan] = delta
    cases = [saved[scan] for scan in wanted]
    for peaks in (
        {140: 900},                              # bezel alone
        {60: 500, 140: 500},                     # bezel wins a tie
        {0: 400, 139: 600, 140: 900},            # both corners under a bezel
        {130: 180, 9: 180},                      # other corners, threshold tie
        {0: 550, 5: 550, 1: 550, 4: 500},        # one plateau and another peak
        {1: 600, 62: 700, 126: 650},             # retain only the two strongest
        {130: 179, 9: 179, 140: 179},            # below threshold, clear both
        {60: 181, 65: 64, 69: 180, 64: 65},      # centroid weight cutoff
    ):
        cases.append([peaks.get(i, 0) for i in range(141)])
    return cases


def fixture_pages():
    # Each pair of signed channels is one little-endian wire word.
    data = b"".join(struct.pack("<142h", *grid, 0) for grid in fixtures())
    if len(data) != 16 * 284:
        raise ValueError("unexpected dual input size")
    return b"".join(bytes([24 + i // 128]) + data[i:i + 128].ljust(128, b"\0")
                    for i in range(0, len(data), 128))


def decode(record, last, inputs=None):
    """Validate the original report, both point slots and (in replay) every input channel."""
    tag = "D" if inputs is None else "T"
    if not re.fullmatch(tag + r"(?: [0-9a-f]{8}){78}", record):
        raise ValueError("invalid dual record")
    body, first, second = record.rsplit(" ", 2)
    scan, report, delta, channels, polls = decode_peaks('"' + body[1:], last)
    if inputs is not None and delta != inputs[(scan - 65) % 16]:
        raise ValueError(f"unexpected replay grid at scan {scan}")
    points = [unpack_point(int(word, 16)) for word in (first, second)]
    expected = [centroid(delta, channel) for channel in channels]
    if points != expected + [None] * (2 - len(expected)):
        raise ValueError(f"scan {scan} reported {points}, expected {expected}")
    return scan, report, points[:len(channels)], polls


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    waits = [[], [], []]
    seen = set()
    last = 0
    inputs = None
    with opener(path, "rt", encoding="ascii") as log:
        for line in log:
            if not last and line.startswith("T "):
                inputs = fixtures()
            last, _, points, polls = decode(line.strip(), last, inputs)
            waits[len(points)].append(polls)
            seen.add((last - 65) % 16)
    if not last or (inputs is not None and len(seen) != 16):
        raise ValueError("incomplete dual recording")
    return waits


def summary(waits):
    return "\n".join(f"{n} points  {len(group)} reports  {median(group):g} median wait polls"
                     for n, group in enumerate(waits) if group)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(summary(replay(parser.parse_args().path)))
