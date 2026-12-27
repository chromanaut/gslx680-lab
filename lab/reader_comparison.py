"""Experiment 180. Compare reader-visible contacts after the same 16-scan calibration."""

import argparse
from collections import Counter, defaultdict
from typing import NamedTuple

from lab import (abrupt_retry, held, live_pairs, neighbor_gates, recovery_audit,
                 reference_age, slow_lifts)
from lab.confirmed_retry import Confirmed


def predictions(rows):
    yield "Five", recovery_audit.five(rows)
    yield "Confirmed", abrupt_retry.replay(rows, Confirmed())
    yield "Abrupt", abrupt_retry.replay(rows, abrupt_retry.candidate())


class Contact(NamedTuple):
    first: int
    stop: int  # exclusive, the lift or cancel index, or end of input
    end: str
    jumps: tuple[int, ...]


def contacts(outputs):
    """Follow one screen ID as in Gslx680::Read, assuming delivery of every report."""
    previous = None
    blocked = False
    for i, out in enumerate(outputs):
        points, home, cancel = out.report
        if home:
            raise ValueError("expected screen-only return")
        if not points and not cancel:
            if previous:
                yield Contact(first, i, "lift", tuple(jumps))
            previous = None
            blocked = False
        elif blocked or cancel or len(points) != 1 or (previous and previous[0] != points[0][0]):
            if previous:
                yield Contact(first, i, "cancel", tuple(jumps))
            previous = None
            blocked = True
        else:
            if not previous:
                first, jumps = i, []
            elif slow_lifts.region(previous[1]) != slow_lifts.region(points[0][1]):
                jumps.append(i)
            previous = points[0]
    if previous:
        yield Contact(first, len(outputs), "open", tuple(jumps))


def stress():
    """Score the twelve rebound scans without inserting a release at the end."""
    totals = defaultdict(Counter)
    for _, _, _, window in abrupt_retry.windows(12):
        for _, _, rows in abrupt_retry.disturbances(window):
            for rule, outputs in predictions(rows):
                if rule != "Five":
                    abrupt_retry.presses(outputs)
                elif any(any(o.shifts) for o in outputs):
                    raise ValueError("Five should close on the initial Home pulse")
                events = list(contacts(outputs[-12:]))
                c = totals[rule]
                c.update(trials=1, pressed=bool(events), split=len(events) > 1, presses=len(events))
                c.update(e.end for e in events)
    for label, counts in totals.items():
        print(label, dict(counts))


GRID = ("grid-onsets", "grid-lifts", "distant-lifts", "distant-movement")
LIFTS = {"slow-singles": "secondary-lifts", "slow-pairs": "secondary-lift-pairs",
         "margin-lifts": "margin-lifts", "retry-lifts": "retry-lifts", "retry-holds": "retry-holds"}


def windows(name, number, frames):
    """Return cue windows, including the hold following a tap in secondary-pairs."""
    tap = neighbor_gates.tap(frames, name, number)
    left = live_pairs.RETURN
    if tap:
        left, right, _, _ = tap
        yield "tap", left, right
        if right is None:
            return
        left = right
    if name in GRID:
        left = held.BEFORE_SECOND + held.SECOND_WINDOW + held.GRID_TAP_DELAY
        kind = "clear"
    elif name in LIFTS:
        label = live_pairs.LIFT_ROUNDS[LIFTS[name]][number - 1]
        kind = {"bottom": "vertical", "center": "vertical", "clear": "clear"}.get(label, "hold")
    elif name == "close-pairs" or (name == "secondary-pairs" and not tap):
        kind = "horizontal"
    elif name in ("gentle-center", "gentle-control", "secondary-pairs"):
        kind = "hold"
    else:
        raise ValueError(f"unknown cue schedule {name}")
    yield kind, left, None


def score(frames, outputs):
    """One requested return, possibly with multiple reference crossings during lift."""
    events = list(contacts(outputs))
    active = [i for i, f in enumerate(frames) if f.down]
    last = active[-1] if active else -1
    reported = [i for e in events for i in range(e.first, e.stop)]
    hits = sum(frames[i].down for i in reported)
    late = [i for i in reported if i > last]
    c = Counter(trials=1, presses=len(events), split=len(events) > 1,
                extra=max(0, len(events) - 1), hit=bool(hits), scans=len(active), hits=hits,
                late=len(late), new=sum(e.first > last for e in events),
                jumps=sum(len(e.jumps) for e in events),
                paired=any(len(o.report[0]) == 2 for o in outputs))
    c.update(e.end for e in events)
    c["single"] = bool(hits and len(events) == 1 and c["lift"])
    return c


def audit(detail=False):
    totals = defaultdict(Counter)
    for device in ("a4", "a4lite"):
        for kind, name, n, frames in abrupt_retry.recordings(device):
            if [f.scan for f in frames] != list(range(17, 1042)):
                raise ValueError("incomplete recording")
            spans = list(windows(name, n, frames)) if kind == "held" else []
            for rule, outputs in predictions([f.samples for f in frames]):
                checks = reference_age.audit(frames, outputs)
                total = totals[rule, "starts"]
                total.update(trials=1, scans=len(frames), releases=checks["release"])
                if kind == "idle":
                    total.update(idle=1, pulses=sum(o.pulse for o in outputs))
                for gesture, left, right in spans:
                    if outputs[left - 1].pulse or (right and outputs[right - 1].pulse):
                        raise ValueError(f"contact at cue boundary {name}/{n}")
                    counts = score(frames[left:right], outputs[left:right])
                    if counts["open"] or bool(counts["scans"]) != (gesture != "clear"):
                        raise ValueError(f"invalid return {name}/{n}")
                    totals[rule, gesture].update(counts)
                    if detail:
                        print(device, name, n, rule, gesture, dict(+counts))
    for (rule, gesture), counts in totals.items():
        print(rule, gesture, dict(+counts))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--detail", action="store_true", help="also show individual cue windows")
    group.add_argument("--stress", action="store_true", help="compare the 20-scan synthetic drops")
    args = parser.parse_args()
    if args.stress:
        stress()
    else:
        audit(args.detail)
