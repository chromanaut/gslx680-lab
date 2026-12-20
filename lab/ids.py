"""Verify the controller's finger assignments in order, including every input point."""

import argparse
import gzip
from pathlib import Path
import re
import struct

from lab.crossings import CASES, grids
from lab.local_noise import samples, signal
from lab.peaks import screen
from lab.tracking import track


RECORDINGS = ("two-finger-touch", "local-touch", "motion-touch", "peaks-touch")
PAGES = 134
LABELS = {0: [], 4: [1], 8: [2], 6: [1, 2], 9: [2, 1], 15: None}


def controls():
    left, right, mid = (100, 300), (500, 300), (300, 300)
    above, below = (300, 100), (300, 500)
    pair = [left, right]
    # After an unresolved match the right finger must start over with ID 1.
    for ambiguous in ([mid], [above, below], [left, left], [left, right, mid]):
        yield from (pair, ambiguous, [right], [])
    yield from ([mid], pair, [right], [])                     # ambiguous join
    yield from ([right], pair, [left], [left], pair, [])      # ID 2 survives and rejoins
    yield from ([below, above], [above, below], [])            # equal x at first contact
    yield from ([left, mid], [(210, 300), (400, 300)], [])    # greedy match would swap IDs
    yield from ([(32, 32), (608, 864)], [(608, 864), (32, 32)], [])


def frames():
    for name in RECORDINGS:
        # One clear frame frees both IDs. Retain every contact, including repeated holds.
        clear = False
        for row in samples(name):
            points = screen(row[-1])[1]
            if points or not clear:
                yield points
            clear = not points
    for path in CASES.values():
        for grid in grids(path, signal):
            yield screen(grid)[1]
        yield []
    yield from controls()


def words(points):
    # Only replay inputs use the top nibble for the count. The second is reserved for IDs.
    a, b = ([x << 16 | y for x, y in points[:2]] + [0, 0])[:2]
    return len(points) << 28 | a, b


def input_pages():
    data = b"".join(struct.pack("<II", *words(points)) for points in frames())
    if len(data) != PAGES * 128:
        raise ValueError("unexpected tracking input size")
    return b"".join(bytes([16 + i // 128]) + data[i:i+128] for i in range(0, len(data), 128))


def verify(lines):
    sequence = list(frames())
    if len(sequence) != PAGES * 16:
        raise ValueError("unexpected tracking frame count")
    expected = track(sequence)
    labels = []
    for page, line in enumerate(lines):
        if page >= PAGES or not re.fullmatch(rf"I {page}(?: [0-9a-f]{{8}}){{32}}", line.strip()):
            raise ValueError(f"invalid tracking page {page}")
        values = [int(w, 16) for w in line.split()[2:]]
        for first, second in zip(values[::2], values[1::2], strict=True):
            i = len(labels)
            if (first, second & 0x0fffffff) != words(sequence[i]):
                raise ValueError(f"unexpected tracking input at frame {i}")
            code = second >> 28
            want = next(expected)
            if code not in LABELS or LABELS[code] != want:
                raise ValueError(f"frame {i} returned ID code {code:x}, expected {want}")
            labels.append(LABELS[code])
    if len(labels) != len(sequence):
        raise ValueError("incomplete tracking log")
    return labels


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        labels = verify(log)
    pairs = labels.count([1, 2]) + labels.count([2, 1])
    print(f"{len(labels)} matches, {pairs} pairs, "
          f"{labels.count(None)} unresolved, {labels.count([])} clear")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    replay(parser.parse_args().path)
