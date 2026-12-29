"""Check interrupt-driven multi-touch delivery and recovery after missing releases."""

import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path
from statistics import median

from lab import multi


TAPS = {"taps": 0x09, "taps-missing": 0x20, "taps-skip": 0x7f}
SINGLE = {"single-clear": 0x90, "single-clear-missing": 0x91, "single-clear-24": 0x94}
SWEEPS = {"delay-up": 0x92, "delay-down": 0x93, "delay-up-24": 0x95, "delay-down-24": 0x96}
DELAYS = (0, 1000, 2000, 2500, 3000, 3500, 4000, 5000)
PAIRS = 64
COMMANDS = {"idle": 0x16, "touch": 0x17, "normal": 0x18, "missing": 0x19, **TAPS, **SINGLE, **SWEEPS}
CYCLES = 32


def single_grids():
    """Eight quiet scans after calibration, then repeat the same electrode."""
    quiet = (0,) * 141
    press = quiet[:52] + (254,) + quiet[53:]
    return [quiet] * 8 + [press, press, press, quiet, press, quiet, quiet, quiet] * PAIRS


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
    wake: int | None = None

    @property
    def active(self):
        return bool(self.contacts or self.home or self.cancel)


def active_timeout(mode):
    return 24 if mode.endswith("-24") else 30


def marker(line, tag, signature, mode):
    kind, time, program, scan, *timeout = line.split()
    # The original 30 ms captures predate the explicit timeout field.
    expected = [] if active_timeout(mode) == 30 else [str(active_timeout(mode))]
    if kind != tag or program != signature or timeout != expected:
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


def check_single(rows, missing):
    """Only an intervening clear can disappear without losing an active scan."""
    index = 0
    for pair in range(PAIRS):
        base = 25 + pair * 8
        for step in range(6):
            if index == len(rows):
                raise ValueError("incomplete single-clear pair")
            row = rows[index]
            if missing and step == 3 and row.scan == base + 4:
                continue  # The tap overwrote the only clear.
            clear = step in (3, 5)
            contacts = [] if clear else [(1, (288, 544))]
            latest = 7 if missing and step == 5 else step
            if (not base + step <= row.scan <= base + latest or row.contacts != contacts
                    or row.home or row.cancel or (row.rise == 0) != (missing and clear)):
                raise ValueError(f"unexpected single-clear pair {pair}, step {step}")
            index += 1
    if index != len(rows):
        raise ValueError("extra single-clear reports")


def single_summary(rows):
    scans = {r.scan: r for r in rows}
    bases = range(25, 25 + 8 * PAIRS, 8)
    clears = [scans[b + 3] for b in bases if b + 3 in scans]
    margins = [scans[r.scan + 1].rise - r.end for r in clears]
    ends = [r for r in rows if not r.active and (r.scan - 25) % 8 >= 5]
    result = [f"separate {len(clears)}/{PAIRS}, joined {PAIRS - len(clears)}, "
              f"final clears on first scan {sum((r.scan - 25) % 8 == 5 for r in ends)}/{PAIRS}"]
    if margins:
        result.append(f"inner clear read completion to next tap IRQ "
                      f"{min(margins)}/{median(margins):g}/{max(margins)} us (min/median/max)")
    return result


def delay_schedule(mode):
    levels = DELAYS if mode.removesuffix("-24") == "delay-up" else DELAYS[::-1]
    return levels * (PAIRS // len(levels))


def verify_delay(mode, lines):
    """A timeout can see the tap before the bridge processes its queued edge."""
    if len(lines) != PAIRS * 7 + 2:
        raise ValueError("incomplete delay sweep")
    begin, first = marker(lines[0], "B", "47534c64", mode)
    finish, last = marker(lines[-1], "E", "47534c64", mode)
    # FreeRTOS can count the first millisecond tick immediately.
    minimum_wait = (active_timeout(mode) - 1) * 1000
    if begin <= 0 or first != 17 or finish <= begin:
        raise ValueError("invalid delay sweep start")
    rows = []
    end = begin
    for pair, delay in enumerate(delay_schedule(mode)):
        i = 1 + pair * 7
        group = [event(lines[i + j]) for j in (0, 1, 2, 3, 5, 6)]
        tag, wake, requested = lines[i + 4].split()
        inner, tap, final = group[3:]
        inner.wake = int(wake)
        if (tag != "W" or int(requested) != delay or inner.wake - group[2].end < minimum_wait
                or inner.start < inner.wake or abs(inner.start - inner.wake - delay) > 100):
            raise ValueError(f"invalid timeout delay in pair {pair}")
        if inner.rise or final.rise or final.start - tap.end < minimum_wait:
            raise ValueError(f"invalid timeout source in pair {pair}")
        for step, row in enumerate(group):
            if not end < row.start < row.end <= finish or row.scan > last:
                raise ValueError(f"invalid read timing in pair {pair}")
            if step in (0, 1, 2, 4):
                # The tap IRQ can arrive during the delay or the I2C read.
                earliest = inner.wake if step == 4 else end
                if not earliest < row.rise <= row.start:
                    raise ValueError(f"invalid IRQ timing in pair {pair}")
            end = row.end
        if inner.active and (inner.scan != tap.scan or inner.contacts != tap.contacts
                             or inner.home or inner.cancel):
            raise ValueError(f"unexpected timeout report in pair {pair}")
        rows.extend(group)
    # Validate the original 64 pairs without counting a duplicate tap twice.
    # Keep the IRQ copy, which carries the edge timestamp.
    check_single([r for i, r in enumerate(rows) if i % 6 != 3 or not r.active], missing=True)
    return rows


def delay_summary(mode, rows):
    groups = {delay: [] for delay in DELAYS}
    for delay, inner, tap in zip(delay_schedule(mode), rows[3::6], rows[4::6], strict=True):
        groups[delay].append((inner, tap))
    result = ["delay_us separate joined inner_retries tap_IRQ_minus_read_start_us (min/median/max)"]
    for delay, pairs in groups.items():
        joined = sum(r.active for r, _ in pairs)
        retries = sum(r.retries for r, _ in pairs)
        leads = [tap.rise - r.start for r, tap in pairs]
        result.append(f"{delay} {len(pairs) - joined} {joined} {retries} "
                      f"{min(leads)}/{median(leads):g}/{max(leads)}")
    inner = rows[3::6]
    joined = sum(r.active for r in inner)
    retried = sum(r.active and r.retries > 0 for r in inner)
    late = sum(final.scan > tap.scan + 1 for tap, final in zip(rows[4::6], rows[5::6], strict=True))
    result.append(f"{PAIRS - joined} separate, {joined} joined ({retried} after retry), "
                  f"{late} final clears after first scan")
    waits = [r.wake - last.end for last, r in zip(rows[2::6], inner, strict=True)]
    margins = [tap.rise - r.end for r, tap in zip(inner, rows[4::6], strict=True) if not r.active]
    result.append(f"last active read end to timeout {min(waits)}..{max(waits)} us, "
                  f"{sum(r.retries for r in rows)} total retries")
    if margins:
        result.append(f"minimum clear read end to tap IRQ for separate pairs {min(margins)} us")
    return "\n".join(result)


def verify(mode, lines):
    if mode in SWEEPS:
        return verify_delay(mode, lines)
    if mode not in COMMANDS or len(lines) < 2:
        raise ValueError("unknown or truncated delivery capture")
    fixed = mode in ("normal", "missing") or mode in TAPS
    missing = mode in ("missing", "taps-missing", "single-clear-missing")
    skip = mode == "taps-skip"
    signature = "47534c49" if missing else "47534c48" if fixed else "47534c47"
    if mode in SINGLE:
        signature = "47534c64" if missing else "47534c63"
    begin, first = marker(lines[0], "B", signature, mode)
    finish, last = marker(lines[-1], "E", signature, mode)
    if begin <= 0 or first != (17 if mode in SINGLE else 65) or last <= first or finish <= begin:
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
        if active and mode not in SINGLE and row.scan != scan + 1:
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
    if mode in SINGLE:
        check_single(rows, missing)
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
    if mode in SWEEPS:
        return delay_summary(mode, rows)
    edges = [r for r in rows if r.rise]
    waits = [r.start - r.rise for r in edges]
    times = [r.end - r.rise for r in edges]
    recovery = [r.end - rows[i-1].end for i, r in enumerate(rows) if not r.rise]
    releases = [b for a, b in zip(rows, rows[1:]) if a.active and not b.active]
    orphan = sum(not r.active for r in rows) - len(releases)
    result = [f"{len(edges)} IRQ reads, {len(recovery)} timeouts, {sum(r.retries for r in rows)} retries, "
              f"{len(releases)} releases"]
    if mode in SINGLE:
        result.extend(single_summary(rows))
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
