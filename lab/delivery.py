"""Check interrupt-driven multi-touch delivery and recovery after missing releases."""

import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path
from statistics import median

from lab import multi


TAPS = {"taps": 0x09, "taps-missing": 0x20, "taps-skip": 0x7f}
COMMANDS = {"idle": 0x16, "touch": 0x17, "normal": 0x18, "missing": 0x19, **TAPS}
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


def tap_grids():
    # Isolate report duration at one electrode. Two clear scans separate taps.
    for peak in (0, 0) + (254, 0, 0, 254, 277, 307, 0, 0) * 2:
        grid = [0] * 141
        grid[52] = peak
        yield grid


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


def check_tap(index, row, missing):
    pair, step = divmod(index, 6)
    offset = (0, 1, 3, 4, 5, 6)[step]
    clear = step in (1, 5)
    contacts = [] if clear else [(1, (288, 544))]
    if (row.scan != 71 + pair * 8 + offset or row.contacts != contacts
            or row.home or row.cancel or (row.rise == 0) != (missing and clear)):
        raise ValueError(f"unexpected tap at pair {pair}, step {step}")


def verify(mode, lines):
    if mode not in COMMANDS or len(lines) < 2:
        raise ValueError("unknown or truncated delivery capture")
    fixed = mode in ("normal", "missing") or mode in TAPS
    missing = mode in ("missing", "taps-missing")
    skip = mode == "taps-skip"
    signature = "47534c49" if missing else "47534c48" if fixed else "47534c47"
    begin, first = marker(lines[0], "B", signature)
    finish, last = marker(lines[-1], "E", signature)
    if begin <= 0 or first != 65 or last <= first or finish <= begin:
        raise ValueError("invalid delivery interval")
    events = lines[1:-1]
    if fixed and len(events) != CYCLES * 12:
        raise ValueError("incomplete delivery replay")
    if mode == "idle" and (events or finish - begin < 10_000_000):
        raise ValueError("unexpected idle activity or short recording")
    if mode == "touch" and (not events or finish - begin < 45_000_000):
        raise ValueError("missing touch or short recording")
    active = False
    end, scan = begin, first
    rows = []
    for index, line in enumerate(events):
        if skip and index % 6 in (0, 2):
            tag, rise = line.split()
            if tag != "K" or active or not end < int(rise) < finish:
                raise ValueError("invalid skipped press")
            end = int(rise)
            continue
        row = event(line)
        rows.append(row)
        if not (end < row.start < row.end <= finish and scan < row.scan <= last):
            raise ValueError("invalid delivery timing or scan")
        if active and row.scan != scan + 1:
            raise ValueError("skipped active scan")
        if not active and not row.active and not (skip and index % 6 == 1):
            raise ValueError("clear while idle")
        if row.rise:
            if not end < row.rise <= row.start:
                raise ValueError("invalid IRQ timestamp")
        elif not missing or not active or row.start - end < 29_000:
            raise ValueError("unexpected timeout")
        if mode in TAPS:
            check_tap(index, row, missing)
        elif fixed:
            check_fixed(index, row, missing)
        active, end, scan = row.active, row.end, row.scan
    if active:
        raise ValueError("missing final release")
    return rows


def read_capture(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        mode = log.readline().strip()
        return mode, verify(mode, log.read().splitlines())


def load(path):
    return read_capture(path)[1]


def replay(path):
    mode, rows = read_capture(path)
    edges = [r for r in rows if r.rise]
    waits = [r.start - r.rise for r in edges]
    times = [r.end - r.rise for r in edges]
    recovery = [r.end - rows[i-1].end for i, r in enumerate(rows) if not r.rise]
    releases = [b for a, b in zip(rows, rows[1:]) if a.active and not b.active]
    orphan = sum(not r.active for r in rows) - len(releases)
    result = [f"{len(edges)} IRQ reads, {len(recovery)} timeouts, {sum(r.retries for r in rows)} retries, "
              f"{len(releases)} releases"]
    if mode in TAPS:
        short = sum((r.scan - 71) % 8 == 1 for r in releases)
        total = CYCLES * 2
        result.append(f"complete taps: one scan {short}/{total}, three scans {len(releases) - short}/{total}")
    if mode == "taps":
        # Each verified pair has one press and clear, then three active reads and a clear.
        for label, first, clear in (("one scan", 0, 1), ("three scans", 2, 5)):
            pairs = list(zip(rows[first::6], rows[clear::6], strict=True))
            widths = [b.rise - a.rise for a, b in pairs]
            gaps = [b.rise - a.end for a, b in pairs]
            result.append(f"{label}: first IRQ to clear IRQ {median(widths):g} us (median), "
                          f"first read completion to clear IRQ {min(gaps)} us (min)")
    if orphan:
        result.append(f"{orphan} clears without a press")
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
