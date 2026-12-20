"""Check interrupt-driven multi-touch delivery and recovery after missing releases."""

import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path
from statistics import median

from lab import multi


COMMANDS = {"idle": 0x16, "touch": 0x17, "normal": 0x18, "missing": 0x19}
CYCLES = 32


def grids():
    # Replay repeats its first two grids for six startup scans, then cycles
    # through the next 16. Each two-scan contact has two clear scans after it.
    left, right, key = {60: 600}, {69: 500}, {140: 700}
    pair = left | right
    for peaks in (
        {}, {},
        pair, right, {}, {},                       # ID 2 survives alone
        left | key, key, {}, {},                   # Home survives alone
        pair, pair | key | {69: 650}, {}, {},      # both IDs plus Home
        pair, pair | {2: 400}, {}, {},             # three peaks cancel the gesture
    ):
        yield [peaks.get(i, 0) for i in range(141)]


@dataclass
class Event:
    rise: int
    start: int
    end: int
    scan: int
    contacts: list
    home: bool
    cancel: bool
    retries: int

    @property
    def active(self):
        return bool(self.contacts or self.home or self.cancel)


def marker(line, tag, signature):
    kind, time, program, scan = line.split()
    if kind != tag or program != signature:
        raise ValueError(f"expected {tag} marker for {signature}")
    return int(time), int(scan)


def event(line):
    tag, rise, start, end, bursts = line.split(maxsplit=4)
    if tag != "D":
        raise ValueError("expected delivery event")
    start, end = int(start), int(end)
    scan, report, _, reads = multi.parse(f"M {end-start} {bursts}")
    return Event(int(rise), start, end, scan, *report, len(reads) - 1)


def check_fixed(index, row, missing):
    left, right = (1, (32, 480)), (2, (608, 480))
    pair = [left, right]
    clear = ([], False, False)
    cycle = (
        (pair, False, False), ([right], False, False), clear,
        ([left], True, False), ([], True, False), clear,
        (pair, False, False), (pair, True, False), clear,
        (pair, False, False), ([], False, True), clear,
    )
    trial, step = divmod(index, 3)
    if (row.scan != 71 + trial * 4 + step
            or (row.contacts, row.home, row.cancel) != cycle[index % len(cycle)]
            or (row.rise == 0) != (missing and step == 2)):
        raise ValueError(f"unexpected delivery at trial {trial}, step {step}")


def verify(mode, lines):
    if mode not in COMMANDS or len(lines) < 2:
        raise ValueError("unknown or truncated delivery capture")
    signature = {"normal": "47534c48", "missing": "47534c49"}.get(mode, "47534c47")
    begin, first = marker(lines[0], "B", signature)
    finish, last = marker(lines[-1], "E", signature)
    if begin <= 0 or first != 65 or last <= first or finish <= begin:
        raise ValueError("invalid delivery interval")
    rows = [event(line) for line in lines[1:-1]]
    fixed = mode in ("normal", "missing")
    if fixed and len(rows) != CYCLES * 12:
        raise ValueError("incomplete delivery replay")
    if mode == "idle" and (rows or finish - begin < 10_000_000):
        raise ValueError("unexpected idle activity or short recording")
    if mode == "touch" and (not rows or finish - begin < 45_000_000):
        raise ValueError("missing touch or short recording")
    active = False
    end, scan = begin, first
    for index, row in enumerate(rows):
        if not (end < row.start < row.end <= finish and scan < row.scan <= last):
            raise ValueError("invalid delivery timing or scan")
        if active and row.scan != scan + 1:
            raise ValueError("skipped active scan")
        if not active and not row.active:
            raise ValueError("clear while idle")
        if row.rise:
            if not end < row.rise <= row.start:
                raise ValueError("invalid IRQ timestamp")
        elif mode != "missing" or not active or row.start - end < 29_000:
            raise ValueError("unexpected timeout")
        if fixed:
            check_fixed(index, row, mode == "missing")
        active, end, scan = row.active, row.end, row.scan
    if active:
        raise ValueError("missing final release")
    return rows


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return verify(log.readline().strip(), log.read().splitlines())


def replay(path):
    rows = load(path)
    edges = [r for r in rows if r.rise]
    waits = [r.start - r.rise for r in edges]
    times = [r.end - r.rise for r in edges]
    recovery = [r.end - rows[i-1].end for i, r in enumerate(rows) if not r.rise]
    result = [f"{len(edges)} IRQs, {len(recovery)} timeouts, {sum(r.retries for r in rows)} retries, "
              f"{sum(not r.active for r in rows)} releases"]
    if edges:
        result.append(f"IRQ to read start {median(waits):g}/{max(waits)} us, "
                      f"completion {median(times):g}/{max(times)} us (median/max)")
    if recovery:
        result.append(f"last active to clear {min(recovery)}/{median(recovery):g}/{max(recovery)} us "
                      "(min/median/max)")
    return "\n".join(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(replay(parser.parse_args().path))
