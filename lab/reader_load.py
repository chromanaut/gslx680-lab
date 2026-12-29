"""Experiments 194 and 195. Check a reader-load trace from the fixed single-clear program."""

import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path


@dataclass(frozen=True)
class Read:
    sequence: int
    irq: int
    start: int
    end: int
    scan: int
    attempts: int
    kind: int


ACTIONS = ("next", "previous", "open", "close")
# Before each action: menu visible, page differs from the starting page.
STATES = ((0, 0), (0, 1), (0, 0), (1, 0))
KINDS = (3, 0, 0, 5, 3, 5)  # down, stationary twice, lift, down, lift
WAIT_US = 24_000


def verify(lines):
    """The viewer drains the touch queue asynchronously. Compare clock times, not log positions."""
    reads, markers = [], []
    for line in lines:
        tag, *fields = line.split()
        values = list(map(int, fields))
        if tag == "D" and len(values) == 7:
            r = Read(*values)
            pair, step = divmod(len(reads), 6)
            if r.sequence != len(reads) + 1 or r.scan != 25 + pair * 8 + step:
                raise ValueError(f"missing or stale read at {r.sequence}")
            if r.attempts != 1 or r.kind != KINDS[step]:
                raise ValueError(f"unexpected transfer or event at {r.sequence}")
            previous = reads[-1].end if reads else 0
            if not previous < r.start < r.end:
                raise ValueError("invalid read interval")
            if r.kind == 5:
                if r.irq or r.start - previous < WAIT_US:
                    raise ValueError("expected a full timeout on lift")
            elif not previous < r.irq <= r.start:
                raise ValueError("expected a fresh interrupt on contact")
            reads.append(r)
        elif tag in ("B", "E") and len(values) == 4:
            number, time, menu, moved = values
            action, done = divmod(len(markers), 2)
            if (number != action or tag != ("B", "E")[done]
                    or (menu, moved) != STATES[(action + done) % 4]
                    or (markers and time <= markers[-1])):
                raise ValueError("unexpected viewer transition")
            markers.append(time)
        else:
            raise ValueError("unknown reader-load record")
    if len(markers) != 24 or not reads or not reads[0].start < markers[0] < markers[-1] < reads[-1].end:
        raise ValueError("incomplete viewer workload")
    windows = list(zip(markers[::2], markers[1::2], strict=True))
    for begin, end in windows:
        if not any(begin <= r.start < r.end <= end and r.kind == 5 for r in reads):
            raise ValueError("transition without a release read")
    return reads, windows


def summary(reads, windows):
    pairs, extra = divmod(len(reads), 6)
    waits = [b.start - a.end for a, b in zip(reads, reads[1:]) if b.kind == 5]
    margins = [tap.irq - clear.end for clear, tap in zip(reads[3::6], reads[4::6])]
    result = [f"{pairs} separate pairs, {extra} trailing reads, {len(reads)} reads, no retries",
              f"{len(waits)} lifts on first clear, wait {min(waits)}..{max(waits)} us",
              f"minimum clear completion to next tap IRQ {min(margins)} us"]
    for i, name in enumerate(ACTIONS):
        during = [r for begin, end in windows[i::4] for r in reads if begin <= r.start < r.end <= end]
        result.append(f"{name}: {len(during)} reads, {sum(r.kind == 5 for r in during)} lifts")
    # A timeout read can finish inside a transition and the next tap arrive outside it.
    # Count the margin only if both belong to the same viewer action.
    for name, offset in (("page", 0), ("menu", 2)):
        intervals = [window for i, window in enumerate(windows) if i % 4 in (offset, offset + 1)]
        gaps = [tap.irq - clear.end for clear, tap in zip(reads[3::6], reads[4::6])
                if any(begin <= clear.start < tap.irq <= end for begin, end in intervals)]
        minimum = f"{min(gaps)} us" if gaps else "unmeasured"
        result.append(f"{name}: {len(gaps)} clear-to-tap intervals, minimum margin {minimum}")
    return "\n".join(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    with gzip.open(parser.parse_args().capture, "rt") as log:
        print(summary(*verify(log)))
