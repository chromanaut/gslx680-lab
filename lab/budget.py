"""Verify the fixed two-contact benchmark and measure idle polling left in a scan."""

import argparse
import gzip
from pathlib import Path
from statistics import median

from lab.coordinates import GRID
from lab.local_noise import correct
from lab.motion import estimates
from lab.peaks import screen_median

PHASES = ("clear", "quiet", "two", "blend", "empty")


def fixture():
    """Match the upright test grid at 0xc00, converting it to acquisition order."""
    grid = [6, -5] * 70
    grid[23:25] = [125, 166]
    grid[32:36] = [106, 504, 488, 88]
    grid[42:46] = [86, 478, 470, 80]
    grid[53:55] = [90, 110]
    grid[85:87] = [130, 81]
    grid[94:98] = [160, 600, 584, 95]
    grid[104:108] = [126, 590, 570, 115]
    grid[115:117] = [90, 99]
    delta = [0] * 141
    for i, channel in enumerate(GRID):
        delta[channel] = grid[i]
    return delta


def expected():
    d = fixture()
    weights = correct(d, "quiet")
    check = 0
    for row in reversed(range(14)):
        for v in weights[row * 10:row * 10 + 10]:
            check = (33 * check + v) & 0xffffffff
    points = estimates(d)

    def packed(method):
        return tuple((x << 16) | y for x, y in points[method])

    return ((0, 0), (round(screen_median(d)), check), packed("quiet"), packed("blend"), (0, 0))


def parse(lines):
    results = expected()
    polls = {name: [] for name in PHASES}
    for scan, line in zip(range(72, 216), lines, strict=True):
        tag, seq, left, a, b = line.split()
        if tag != "," or int(seq) != scan or not 0 < int(left) < 65536:
            raise ValueError(f"invalid interval at scan {scan}")
        i = scan - 72
        phase = (i + i // 4) % 4 if scan < 200 else 4
        if (int(a, 16), int(b, 16)) != results[phase]:
            raise ValueError(f"wrong {PHASES[phase]} result at scan {scan}")
        polls[PHASES[phase]].append(65536 - int(left))
    return polls


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as f:
        return parse(f)


def summarize(polls):
    reference = median(polls["empty"])
    for name, counts in polls.items():
        typical = median(counts)
        print(f"{name:6}  {len(counts):2} intervals  {min(counts)}–{max(counts)} polls  "
              f"median {typical:g}  {typical/reference:.1%} of empty wait")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    for path in parser.parse_args().logs:
        print(path)
        summarize(load(path))
