"""Experiment 89. Follow a center lift after a real bottom tap until expiry."""

import argparse
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from lab.baseline import starts_from_log
from lab.coordinates import THRESHOLD
from lab.distant_recovery import edge_runs
from lab.held import BEFORE_SECOND, SECOND_LIFTS, SECOND_WINDOW
from lab.idle_rises import geometry, strongest_pair
from lab.recovery import CLOSED
from lab.retap_coverage import target
from lab.retap_timing import rises
from lab.second_contact import BOTTOM, bottom_issue


def placement(start, frames, lift):
    """Judge only the setup and initial lift. Later reports remain outcomes."""
    if lift < BEFORE_SECOND + SECOND_WINDOW:
        return "early lift"
    if (target(start) is None or min(start.channels) < 30
            or min(max(bank[:start.width]) for bank in start.offsets) < THRESHOLD):
        return "uncertain center"
    if any(f.home or f.bezel >= THRESHOLD for f in frames[:lift]):
        return "Home during hold"
    points = [i for i, f in enumerate(frames[:lift]) if f.point is not None]
    return bottom_issue(start, frames, lift, points)


@dataclass(frozen=True)
class Window:
    scans: int
    peak: int
    margin: int
    step: int
    pair: int
    local_pair: float


def measure(start, frames, candidate, lift):
    """Use final shifts only after the follow-up opportunity, within this trial."""
    if candidate.state in (0, CLOSED):
        return None
    begin = max(lift, candidate.state + 2 - frames[0].scan)
    tail = frames[begin:]
    if len(tail) < 2:
        return None
    channels = start.channels[:start.width]
    near = geometry(channels)
    # Skip the proxy bottom electrode and Home.
    shifted = {c: v for c, v in zip(channels, candidate.shifts[1:-1], strict=True) if v}
    margin = min(THRESHOLD - f.samples[i] - shifted[c]
                 for f in tail for i, c in enumerate(channels) if c in shifted)
    step = pair = local_pair = 0
    for before, after in pairwise(tail):
        old, new = before.samples[:-1], after.samples[:-1]
        raw = {c: b - a for c, a, b in zip(channels, old, new, strict=True)}
        step = max(step, max(raw[c] for c in shifted))
        pair = max(pair, strongest_pair(raw, near))
        local_pair = max(local_pair, strongest_pair(rises(channels, new, old), near))
    return Window(len(tail), max(candidate.peaks[begin:]), margin, step, pair, local_pair)


@dataclass(frozen=True)
class Trial:
    lift: int | None
    bottom: int
    returns: int
    screen: int
    home: int
    reason: str | None
    projected: int | None = None
    projected_home: int | None = None
    window: Window | None = None


def analyze(start, frames):
    lift = next((i for i, f in enumerate(frames) if not f.down), None)
    bottom = {f.scan: f.screen_peak for f in frames[:lift]
              if isinstance(f.point, tuple) and f.point[1] >= BOTTOM}
    if lift is None:
        return Trial(None, len(bottom), 0, 0, 0, "no lift")
    screen = tuple(f.screen_peak >= THRESHOLD for f in frames)
    home = tuple(f.home for f in frames)
    observed = (frames[lift].scan, len(bottom), sum(f.down for f in frames[lift:]),
                sum(screen[lift:]), sum(home[lift:]))
    reason = placement(start, frames, lift)
    if reason:
        return Trial(*observed, reason)
    base, _, candidate = edge_runs(start, frames, bottom)
    if (base.state != start.rule.state or base.shifts[1:] != tuple(start.rule.shift)
            or base.screen != screen or base.home != home):
        return Trial(*observed, "ordinary replay mismatch")
    if candidate.screen[:lift] != screen[:lift] or candidate.home[:lift] != home[:lift]:
        return Trial(*observed, "changed hold reports")
    return Trial(*observed, None, sum(candidate.screen[lift:]), sum(candidate.home[lift:]),
                 measure(start, frames, candidate, lift))


def trials(path):
    segments = list(starts_from_log(path, expected="follow-second-lifts"))
    if len(segments) != 2 * SECOND_LIFTS:
        raise ValueError("expected one fresh reference and one held start per trial")
    return [analyze(start, frames) for start, frames in segments[1::2]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    rows = trials(parser.parse_args().log)
    for n, row in enumerate(rows, 1):
        print(n, row)
    windows = [r.window for r in rows if r.window]
    if windows:
        print(f"{len(windows)}/{len(rows)} settled windows, {sum(w.scans for w in windows)} scans",
              "peak", max(w.peak for w in windows), "minimum margin", min(w.margin for w in windows),
              "largest step", max(w.step for w in windows), "pair", max(w.pair for w in windows),
              "local pair", max(w.local_pair for w in windows))


if __name__ == "__main__":
    main()
