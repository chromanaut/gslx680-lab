"""Replay rising-edge delivery and active-contact timeouts on the A4."""

from dataclasses import dataclass
import gzip
from pathlib import Path
import re
from statistics import median
import sys

from lab.compact import Poll, parse_poll


@dataclass(frozen=True)
class Event:
    request: int
    end: int
    rise: int
    poll: Poll | None

    @property
    def active(self):
        return self.poll is not None and self.poll.point is not None


def parse(line, previous=None):
    match = re.fullmatch(r"& (\d+) (\d+)(?: (< .+))?", line)
    if not match:
        raise ValueError("invalid reader record")
    request, value = map(int, match.group(1, 2))
    if previous and request < previous.end:
        raise ValueError("overlapping reader requests")
    if not match[3]:
        if value <= request or (previous and previous.active):
            raise ValueError("invalid idle wait")
        return Event(request, value, 0, None)
    poll = parse_poll(match[3], previous.poll if previous else None)
    start = poll.end_us - poll.duration_us
    # A queued rise may predate this USB request.
    if start < request or value > start:
        raise ValueError("invalid reader timing")
    # One tick of tolerance for a 30 ms wait on the 1 kHz reader clock.
    if not value and (not previous or not previous.active or start - previous.end < 29000):
        raise ValueError("unexpected timeout read")
    return Event(request, poll.end_us, value, poll)


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    events = []
    with opener(path, "rt", encoding="ascii") as f:
        mode = f.readline().strip()
        if mode not in ("idle", "touch", "missing"):
            raise ValueError("unknown reader mode")
        for line in f:
            events.append(parse(line.strip(), events[-1] if events else None))
    if not events:
        raise ValueError("empty reader recording")
    return mode, events


def summarize(mode, events):
    polls = [e.poll for e in events if e.poll]
    rises = [e for e in events if e.rise]
    delays = [e.poll.end_us - e.poll.duration_us - e.rise for e in rises]
    if any(b.rise <= a.rise for a, b in zip(rises, rises[1:])):
        raise ValueError("out-of-order rising edges")
    if any(b.scan < a.scan or (a.scan == b.scan and a.point != b.point) for a, b in zip(polls, polls[1:])):
        raise ValueError("inconsistent report sequence")
    active = [(a, b) for a, b in zip(events, events[1:]) if a.active]
    skipped = sum(max(0, b.poll.scan - a.poll.scan - 1) for a, b in active)
    releases = [(a, b) for a, b in active if not b.active]
    recovered = [b.end - a.end for a, b in releases if not b.rise]
    span = events[-1].end - events[0].request
    busy = sum(p.duration_us for p in polls)
    lines = [f"{mode}  {span / 1e6:.2f} s, {len(events) - len(polls)} idle waits, "
             f"{len(polls)} report reads ({busy / span:.2%} of elapsed time)",
             f"{len(rises)} rising edges, {len(polls) - len(rises)} timeout reads, "
             f"{len(releases)} releases, {len(recovered)} by timeout"]
    if active:
        lines.append(f"{skipped} skipped scans during contact")
    if delays:
        lines.append(f"Rise to read (us)  median {median(delays):g}  max {max(delays)}")
    if recovered:
        lines.append(f"Last contact to clear read (us)  median {median(recovered):g}  max {max(recovered)}")
    if events[-1].active:
        lines.append("Recording ended during contact")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summarize(*load(Path(sys.argv[1]))))
