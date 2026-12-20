"""Measure reader-side report delivery from compact bridge logs."""

from dataclasses import dataclass
import gzip
from pathlib import Path
import re
from statistics import median
import sys

from lab.reports import unpack_point


@dataclass(frozen=True)
class Poll:
    scan: int
    point: tuple[int, int] | str | None
    end_us: int
    duration_us: int
    attempts: int


def parse_poll(reply, previous=None):
    if not re.fullmatch(r"< [0-9a-f]{8} [0-9a-f]{8} [0-9]+ [0-9]+ [1-4]", reply):
        raise ValueError("invalid compact record")
    _, scan, word, end, duration, attempts = reply.split()
    poll = Poll(int(scan, 16), unpack_point(int(word, 16)), int(end), int(duration), int(attempts))
    if poll.scan <= 64 or (previous and poll.scan < previous.scan):
        raise ValueError("invalid compact scan number")
    if previous and poll.scan == previous.scan and poll.point != previous.point:
        raise ValueError("position changed within one scan")
    if not 0 < poll.duration_us <= poll.end_us - (previous.end_us if previous else 0):
        raise ValueError("invalid compact timing")
    return poll


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    polls = []
    with opener(path, "rt", encoding="ascii") as f:
        for line in f:
            polls.append(parse_poll(line.strip(), polls[-1] if polls else None))
    return polls


def distinct(polls):
    """Keep the first observation of each scan, including unchanged positions."""
    return [p for i, p in enumerate(polls) if i == 0 or p.scan != polls[i-1].scan]


def summarize(polls):
    fresh = distinct(polls)
    if len(fresh) < 2:
        raise ValueError("need at least two distinct scans")
    missed = fresh[-1].scan - fresh[0].scan + 1 - len(fresh)
    elapsed = (fresh[-1].end_us - fresh[0].end_us) / 1e6
    times = sorted(p.duration_us for p in polls)
    retried = sum(p.attempts > 1 for p in polls)
    screen = sum(isinstance(p.point, tuple) for p in fresh)
    bezel = sum(p.point == "bezel" for p in fresh)
    p95 = times[(95 * len(times) - 1) // 100]  # nearest rank
    span = polls[-1].end_us - polls[0].end_us + polls[0].duration_us
    pause = max(b.end_us - b.duration_us - a.end_us for a, b in zip(polls, polls[1:]))
    return (f"{len(polls)} polls, {len(fresh)} distinct scans, {len(polls) - len(fresh)} repeated, {missed} missed\n"
            f"{(len(fresh) - 1) / elapsed:.2f} distinct reports/s, {screen} screen, {bezel} bezel, "
            f"{len(fresh) - screen - bezel} clear\n"
            f"Reader time per poll (us)  median {median(times):g}  p95 {p95}  max {times[-1]}  retried {retried}\n"
            f"Time in polls {sum(times) / span:.1%}, longest pause between polls {pause} us")


if __name__ == "__main__":
    print(summarize(load(Path(sys.argv[1]))))
