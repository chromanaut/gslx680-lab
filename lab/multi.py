"""Verify 24-byte multi-touch reads against the repeating controller input sequence."""

import argparse
import gzip
from pathlib import Path
import re
from statistics import median
import struct

from lab import dual, ids
from lab.coordinates import THRESHOLD
from lab.peaks import screen
from lab.tracking import track


SAMPLES = 2048
HOME = 0x03a01020


def frames():
    """Experiment 47 followed by joins, strength swaps, lifts and cancellations."""
    for grid in dual.fixtures():
        yield screen(grid)[1], grid[140] >= THRESHOLD
    a, b, mid = (100, 300), (500, 300), (300, 300)
    yield from (
        ([], False), ([], True), ([a], True), ([b, a], True),
        ([a, b], False), ([b], False), ([b], True), ([], True),
        ([], False), ([b, a], False), ([mid], True), ([b], False),
        ([a, b], False), ([a, a], False), ([(608, 864), (32, 32)], True), ([], False),
    )


def input_pages():
    data = bytearray()
    for points, home in frames():
        a, b = ids.words(points)
        data.extend(struct.pack("<II", a, b | (home << 31)))
    if len(data) != 256:
        raise ValueError("expected 32 multi-touch inputs")
    return bytes([16]) + data[:128] + bytes([17]) + data[128:]


def reference():
    sequence = list(frames())
    labels = track(points for points, _ in sequence)
    for (points, home), fingers in zip(sequence, labels, strict=True):
        contacts = [] if fingers is None else sorted(zip(fingers, points, strict=True))
        yield contacts, home, fingers is None


def consistent(words):
    head, _, _, _, scan, tail = words
    return head == tail and head & 0x8000 != 0 and head >> 16 == scan & 0xffff


def decode(words):
    header, *slots, scan, _ = words
    count = header & 255
    cancel = bool(header & 0x100)
    if not consistent(words) or header & 0x7e00 or count > 3 or any(slots[count:]):
        raise ValueError("invalid multi-touch header or padding")
    slots = slots[:count]
    home = bool(slots and slots[-1] == HOME)
    if home:
        slots.pop()
    contacts = []
    for word in slots:
        finger = word >> 28
        x, y = word & 0xffff, 896 - ((word >> 16) & 0xfff)
        if (cancel or finger not in (1, 2) or (contacts and finger <= contacts[-1][0])
                or not 32 <= x <= 608 or not 32 <= y <= 864):
            raise ValueError("invalid multi-touch contact")
        contacts.append((finger, (x, y)))
    return scan, (contacts, home, cancel)


def parse(line):
    match = re.fullmatch(r"M ([1-9][0-9]*) ([0-9a-f]{48}(?: [0-9a-f]{48}){0,3})", line)
    if not match:
        raise ValueError("invalid multi-touch read")
    reads = [struct.unpack("<6I", bytes.fromhex(block)) for block in match[2].split()]
    if any(consistent(r) for r in reads[:-1]):
        raise ValueError("retried a complete report")
    scan, report = decode(reads[-1])
    return scan, report, int(match[1]), reads


def summarize(lines):
    expected = list(reference())
    seen = set()
    times = []
    retries = 0
    previous = None
    wrapped = False
    zero = False
    for line in lines:
        scan, report, duration, reads = parse(line.strip())
        if report != expected[scan % 32]:
            raise ValueError(f"unexpected report at scan {scan:08x}")
        if previous is not None:
            if (scan - previous) % (1 << 32) >= 1 << 31:
                raise ValueError("scan moved backwards")
            wrapped |= scan < previous
        zero |= scan == 0
        previous = scan
        seen.add(scan % 32)
        retries += len(reads) - 1
        times.append(duration)
    if len(times) != SAMPLES or len(seen) != 32 or not wrapped or not zero:
        raise ValueError("incomplete multi-touch replay")
    return (f"{len(times)} verified, {retries} retries, {median(times):g} us median, "
            f"{max(times)} us max, all 32 inputs and scan wrap observed")


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return summarize(log)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(replay(parser.parse_args().path))
