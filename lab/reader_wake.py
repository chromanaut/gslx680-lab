"""Experiment 196. Replay a battery-powered reader's touch and wake records."""

import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path


@dataclass(frozen=True)
class Read:
    index: int
    signal: int
    start: int
    end: int
    scan: int
    sleeps: int
    flags: int

    @property
    def kind(self):
        return self.flags >> 16

    @property
    def source(self):
        # Rising edge, positive-duration GPIO wake, or wake callback fallback.
        return self.flags & 7


def verify(lines, *, allow_partial=False):
    begin, *events, finish = lines
    marker, *fields = begin.split()
    start, end, sleeps, asleep_us, count, dropped, expired = map(int, fields)
    if (marker != "B" or not 0 < start < end or not 0 < asleep_us <= end - start
            or sleeps <= 0 or dropped < 0 or not 0 < count == len(events) <= 512 or finish != f"E {count}"):
        raise ValueError("incomplete wake recording or no light sleep")
    if dropped and not allow_partial:
        raise ValueError(f"incomplete capture: {dropped} reads lost")
    reads = []
    down = False
    for i, line in enumerate(events, 1):
        tag, *fields = line.split()
        if len(fields) != 7:
            raise ValueError(f"wrong number of fields at {i}")
        r = Read(*map(int, fields))
        prev = reads[-1] if reads else None
        if (tag != "D" or r.index != i or not (prev.end if prev else start) < r.start < r.end <= end
                or not (prev.sleeps if prev else 0) <= r.sleeps <= sleeps):
            raise ValueError(f"invalid clock, sequence or sleep count at {i}")
        if not r.source or not start <= r.signal <= r.start or r.source & 6 == 6:
            raise ValueError(f"missing or invalid interrupt at {i}")
        if (r.flags & 0xffe0) != 0x100 or r.kind not in (0, 3, 4, 5):
            raise ValueError(f"failed transfer, retry or unexpected event at {i}")
        if bool(r.flags & 8) != down or bool(r.flags & 16) != down:
            raise ValueError(f"unexpected timer state at {i}")
        if r.scan <= 16 or (prev and (r.scan < prev.scan or (down and r.scan > prev.scan + 1))):
            raise ValueError(f"unexpected scan at {i}")
        if prev and r.scan == prev.scan:
            if r.kind:
                raise ValueError("repeated scan delivered an event")
        elif r.kind == 3 and not down:
            down = True
        elif r.kind == 5 and down:
            down = False
        elif not down or r.kind not in (0, 4):
            raise ValueError(f"unexpected gesture sequence at {i}")
        reads.append(r)
    if expired or (down and not dropped):
        raise ValueError("timeout or unfinished gesture")
    return reads, sleeps, asleep_us, dropped


def groups(reads):
    """Group contact starts by pauses of at least half the four-second cue spacing."""
    result = []
    lift = None
    for r in reads:
        if r.kind == 5:
            lift = r.start
        elif r.kind == 3:
            if lift is None or r.start - lift >= 2_000_000:
                result.append([])
            result[-1].append(r)
    return result


def summary(reads, sleeps, asleep_us, dropped):
    contacts = [r for r in reads if r.kind == 3]
    releases = [r for r in reads if r.kind == 5]
    repeats = [b for a, b in zip(reads, reads[1:]) if a.scan == b.scan]
    gpio = [r for r in contacts if r.source & 2]
    lines = [f"{sleeps} sleeps, {asleep_us} us asleep, {len(reads)} reads",
             f"{len(contacts)} contacts, {len(releases)} lifts, {len(gpio)} downs with GPIO wake",
             f"{sum(bool(r.flags & 16) for r in reads)} timer stops, no timeouts",
             f"{len(repeats)} repeated scans, no events from repeats"]
    starts = groups(reads)
    lines.append("contact starts per group: " + " ".join(str(len(g)) for g in starts))
    lines.append(f"{sum(bool(g[0].source & 2) for g in starts)}/{len(starts)} groups began with GPIO wake")
    if len(starts) != 8 or any(len(g) != 1 for g in starts):
        lines.append("Gesture count differs from the eight cues")
    if dropped:
        lines.insert(0, f"INCOMPLETE: {dropped} reads lost, counts cover only retained records")
    if gpio:
        delays = [r.start - r.signal for r in gpio]
        lines.append(f"GPIO wake callback to down read {min(delays)}..{max(delays)} us")
    return "\n".join(lines)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("capture", type=Path)
    parser.add_argument("--partial", action="store_true", help="describe an incomplete recording")
    args = parser.parse_args()
    with gzip.open(args.capture, "rt") as log:
        try:
            print(summary(*verify(log.read().splitlines(), allow_partial=args.partial)))
        except ValueError as error:
            parser.error(str(error))
