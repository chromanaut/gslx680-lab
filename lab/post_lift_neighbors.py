"""Experiment 120. Measure neighboring rises after real lifts without injecting signals."""

from collections import defaultdict
from typing import NamedTuple

from lab.baseline import starts
from lab.grid_recovery import center_contact, verify
from lab.guarded_retaps import grid_recordings
from lab.held import ONSET_TRIALS
from lab.peaks import NEIGHBORS
from lab.retap_reference import Reference
from lab.retap_rise_only import proposals_with_home
from lab.retap_timing import rises
from lab.short_gap import wide_tap


EDGE = 8
PHASES = ("Lift", "Quiet", "Approach", "Retap", "Release", "Tail")


def recordings():
    yield from grid_recordings()
    segments = list(starts("grid-onsets-a4"))
    if len(segments) != 2 * len(ONSET_TRIALS):
        raise ValueError("missing marked A4 reference or hold")
    for n, ((start, frames), (_, retap)) in enumerate(zip(segments[1::2], ONSET_TRIALS, strict=True), 1):
        center, down = center_contact(start, frames)
        lift = down.index(False)
        tap = wide_tap(frames) if retap else (len(frames),) * 2
        yield 116, n, start, frames, center, lift, tap


def phase(i, lift, begin, end):
    """Keep release and approach transitions separate from longer quiet intervals."""
    if i < lift + EDGE:
        return "Lift"
    if i < begin:
        return "Approach" if begin < end and i >= begin - EDGE else "Quiet"
    if i < end:
        return "Retap"
    return "Release" if i < end + EDGE else "Tail"


def strengths(previous, current, center):
    """Second-largest rise around the held electrode and around any screen cell."""
    delta = rises(range(140), current[:140], previous[:140])
    seconds = {c: sorted(delta[j] for j in near)[-2] for c, near in NEIGHBORS.items()}
    return seconds[center], max(seconds.values())


class Scan(NamedTuple):
    exp: int
    trial: int
    scan: int
    phase: str
    held: float
    anywhere: float
    before_tap: int | None
    proposed: bool
    retry: bool
    guard: bool
    two: bool


class Decision(NamedTuple):
    ordinary: bool
    proposed: bool
    retry: bool
    guard: bool
    two: bool


def decisions(start, frames):
    """Replay both fixed rules and expose any one-scan partial retry."""
    guard = Reference(True, distant_limit=24)
    two = Reference(True, retain_partial=True, distant_limit=24, partial_limit=24, partial_neighbors=(2, 24))
    stream = proposals_with_home(start.channels, frames, pause_home=True)
    for f, (ordinary, extra, paused) in zip(frames, stream, strict=True):
        samples = f.samples[:140]
        retry = two.partial_samples is not None
        first = guard.step(samples, ordinary, extra, require_neighbor=paused)
        second = two.step(samples, ordinary, extra, require_neighbor=paused)
        yield Decision(ordinary, extra is not None, retry, first, second)


def measure(exp, trial, start, frames, center, lift, tap):
    """Replay from startup so neither rule loses its pre-lift history."""
    verify(start, frames)
    begin, end = tap
    if not 0 < lift < begin <= end <= len(frames) or begin - lift < 2 * EDGE:
        raise ValueError("missing lift or overlapping transition windows")
    if (begin == end and end != len(frames)) or (begin < end and end + EDGE > len(frames)):
        raise ValueError("incomplete release window")
    for i, (f, decision) in enumerate(zip(frames, decisions(start, frames), strict=True)):
        if i < lift:
            continue
        if f.down != (begin <= i < end) or f.home:
            raise ValueError("unexpected reference contact or Home report")
        held, anywhere = strengths(frames[i - 1].samples, f.samples, center)
        before = begin - i if i < begin < end else None
        yield Scan(exp, trial, f.scan, phase(i, lift, begin, end), held, anywhere, before,
                   decision.proposed, decision.retry, decision.guard, decision.two)


def groups():
    result = defaultdict(list)
    for recording in recordings():
        device = "A4" if recording[0] == 116 else "Lite"
        for row in measure(*recording):
            result[device, row.phase].append(row)
    return result


def main():
    data = groups()
    print("Device, phase, scans, held >=24, max, anywhere >=24, max, proposals, retries, Guard, Two24")
    for device in ("A4", "Lite"):
        for label in PHASES:
            rows = data[device, label]
            print(device, label, len(rows), sum(r.held >= 24 for r in rows), max(r.held for r in rows),
                  sum(r.anywhere >= 24 for r in rows), max(r.anywhere for r in rows),
                  sum(r.proposed for r in rows), sum(r.retry for r in rows),
                  sum(r.guard for r in rows), sum(r.two for r in rows))
            for r in rows:
                if r.retry or r.guard != r.two or (label != "Retap" and r.anywhere >= 24):
                    print(" ", r)


if __name__ == "__main__":
    main()
