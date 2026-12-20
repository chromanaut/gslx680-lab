"""Replay controller reset to first usable report, timed by the A4 bridge."""

from dataclasses import dataclass
import gzip
from itertools import pairwise
from math import ceil
from pathlib import Path
import re
from statistics import median
import sys

from lab.reports import unpack_point


SAMPLES = (32, 16, 8, 4)
ORDER = SAMPLES * 30


@dataclass(frozen=True)
class Trial:
    samples: int
    times: tuple[int, ...]
    clean: bool

    @property
    def durations(self):
        # Exclude the follow-up read from reset-to-ready time.
        ready = self.times[:-1]
        return tuple(b - a for a, b in pairwise((0, *ready))) + (ready[-1],)


def parse(line, expected):
    if not re.fullmatch(r"\*( \d+){8}( \d+ [0-9a-f]{8}){2}", line):
        raise ValueError("invalid boot record")
    _, count, *times, first, point, second, follow = line.split()
    if int(count) != expected:
        raise ValueError("unexpected baseline length")
    times = tuple(map(int, times))
    if any(b <= a for a, b in pairwise((0, *times))):
        raise ValueError("invalid startup timestamps")
    clean = (int(first), int(second)) == (2 * expected + 1, 2 * expected + 2)
    clear = (unpack_point(int(point, 16)), unpack_point(int(follow, 16))) == (None, None)
    return Trial(expected, times, clean and clear)


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return [parse(line.strip(), n) for line, n in zip(log, ORDER, strict=True)]


def p95(values):
    ordered = sorted(values)
    return ordered[ceil(0.95 * len(ordered)) - 1]


def summarize(trials):
    lines = ["samples clean    reset    setup   upload  warm-up baseline   report    total (ms)"]
    for n in SAMPLES:
        group = [trial for trial in trials if trial.samples == n]
        valid = [trial.durations for trial in group if trial.clean]
        lines.append(f"{n:2}       {len(valid)}/{len(group)}")
        if valid:
            columns = list(zip(*valid))
            for label, stat in (("median", median), ("p95", p95)):
                lines.append(f"  {label:>11} " + " ".join(f"{stat(xs)/1000:8.3f}" for xs in columns))
    return "\n".join(lines)


if __name__ == "__main__":
    print(summarize(load(Path(sys.argv[1]))))
