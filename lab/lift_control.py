"""Experiment 83. Fixed-duration recordings after a lift without a requested retap."""

import argparse
from dataclasses import dataclass
from pathlib import Path

from lab.baseline import starts_from_log
from lab.coordinates import THRESHOLD
from lab.four_scan import proposal, replay
from lab.held import AFTER_LIFT, HOLD_SCANS, LIFT_TRIALS
from lab.home import BOTTOM_ROW
from lab.post_lift import Reading, measure
from lab.recovery import CLOSED
from lab.retap_coverage import target


@dataclass(frozen=True)
class Trial:
    center: int | None
    held: int
    lift: int | None
    returns: int | None
    reference_peak: int | None
    screen: int
    bottom: int
    after: int | None
    closed: bool
    home: int
    two: int
    first: Reading | None


def analyze(start, frames):
    if len(frames) != HOLD_SCANS + AFTER_LIFT:
        raise ValueError("incomplete lift trial")
    # Use the first clear scan after the cue only to describe release.
    # Neither the recording length nor proposal selection depends on it.
    post = frames[HOLD_SCANS:]
    lift = next((i for i, f in enumerate(post) if not f.down), None)
    tail = post[lift:] if lift is not None else []
    first = None
    decision = proposal(start, frames)
    if decision:
        i, shifts = decision
        if i + 1 < len(frames):
            first = measure(start, frames[i], frames[i+1], shifts)
    return Trial(
        center=target(start),
        held=sum(f.down for f in frames[:HOLD_SCANS]),
        lift=lift,
        returns=sum(f.down for f in tail) if tail else None,
        reference_peak=max((f.peak for f in tail), default=None),
        screen=sum(f.screen_peak >= THRESHOLD for f in frames),
        bottom=sum(isinstance(f.point, tuple) and f.point[1] >= BOTTOM_ROW for f in frames),
        after=sum(f.screen_peak >= THRESHOLD for f in tail) if tail else None,
        closed=start.rule.state == CLOSED,
        home=sum(f.home for f in frames),
        two=sum(replay(start, frames)["Two"].screen),
        first=first,
    )


def trials(path):
    segments = list(starts_from_log(path, expected="follow-lifts"))
    if len(segments) != LIFT_TRIALS * 2:
        raise ValueError("expected a fresh reference and held start per trial")
    return [analyze(start, frames) for start, frames in segments[1::2]]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    results = trials(parser.parse_args().log)
    print("Trial Center Held Delay Returns RefPeak Screen Bottom After Home Closed LocalTwo First Rise Peak Coverage")
    for number, t in enumerate(results, 1):
        first = t.first
        measurement = (f"{first.scan} {first.shared:g} {first.peak} "
                       f"{'complete' if first.complete else 'partial'}" if first else "- - - missing")
        print(number, t.center, t.held, t.lift, t.returns, t.reference_peak, t.screen, t.bottom,
              t.after, t.home, t.closed, t.two, measurement)
    print(f"{sum(t.lift is None for t in results)} unresolved lifts")
    rows = [t.first for t in results if t.first is not None]
    print(f"{len(rows)}/{len(results)} adjacent proposals, {sum(r.complete for r in rows)} complete")
    if rows:
        print(f"Maximum shared rise {max(r.shared for r in rows):g}, "
              f"projected peak {max(r.peak for r in rows)}, Two accepted {sum(r.two for r in rows)}")


if __name__ == "__main__":
    main()
