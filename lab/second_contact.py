"""Experiment 87. Compare center retaps with and without an intervening bottom tap."""

import argparse
from dataclasses import dataclass
from pathlib import Path

from lab.baseline import starts_from_log
from lab.centered_retaps import interval, peak_channels
from lab.coordinates import PITCH, THRESHOLD
from lab.distant_recovery import edge_runs
from lab.held import BEFORE_SECOND, SECOND_CONTACT, SECOND_WINDOW
from lab.peaks import NEIGHBORS
from lab.recovery import CLOSED
from lab.retap_coverage import target


BOTTOM = 12 * PITCH


@dataclass(frozen=True)
class Trial:
    second: bool
    held: int
    returned: int
    edge: int
    decision: int | None
    gap: int
    length: int
    reference: int
    screen: int
    reports: int
    outside: int
    projected: int | None
    other_changes: int | None


def near(a, b):
    return a == b or b in NEIGHBORS[a]


def bottom_issue(start, frames, lift, points, *, require_closure=True):
    """Require one bottom contact. Only the ordinary rule must close on it."""
    if not points:
        return "no second contact"
    if points[0] < BEFORE_SECOND or any(frames[i].point[1] < BOTTOM for i in points):
        return "early or misplaced contact"
    if points[-1] - points[0] + 1 != len(points):
        return "interrupted second contact"
    if lift - points[-1] - 1 < 24:
        return "second contact too close to lift"
    if require_closure and (start.rule.state != CLOSED or start.decision != frames[points[0]].scan):
        return "closure did not coincide with second contact"
    return None


def analyze(start, frames, second):
    """Exclude ambiguous gestures using the reference, independently of retap detection."""
    if any(f.home or f.bezel >= THRESHOLD for f in frames):
        return "Home activity"
    event = interval(frames)
    if event is None:
        return "missing or interrupted hold, lift or retap"
    gap, begin, end = event
    lift = begin - gap
    if lift < BEFORE_SECOND + SECOND_WINDOW or gap < 24:
        return "early lift or retap"
    held = target(start)
    if (held is None or min(start.channels) < 30
            or min(max(bank[:start.width]) for bank in start.offsets) < THRESHOLD):
        return "uncertain held location"
    tap = frames[begin:end]
    peak = max(f.peak for f in tap)
    strongest = {c for f in tap if f.peak == peak for c in peak_channels(start, f)}
    if len(strongest) != 1:
        return f"tied retap peak on {sorted(strongest)}"
    returned = next(iter(strongest))
    if not near(held, returned):
        return "retap away from the original spot"

    # A distant pulse enters the model only while the center remains held.
    points = [i for i, f in enumerate(frames[:lift]) if f.point is not None]
    if not second and points:
        return "contact during control hold"
    if second:
        issue = bottom_issue(start, frames, lift, points)
        if issue:
            return issue
    if any(f.point and f.point[1] >= BOTTOM for f in frames[lift:]):
        return "bottom contact after lift"

    peaks = {frames[i].scan: frames[i].screen_peak for i in points}
    base, _, candidate = edge_runs(start, frames, peaks)
    actual = tuple(f.screen_peak >= THRESHOLD for f in frames)
    # Preserve the device result even if the recorded rows cannot reproduce it.
    projected = other_changes = None
    if (base.state == start.rule.state and base.screen == actual
            and base.shifts[1:] == tuple(start.rule.shift) and not any(base.home)):
        predicted = candidate.screen
        projected = sum(predicted[begin:end])
        # Never exclude a replay because it creates an unwanted report.
        other_changes = sum(home or (not begin <= i < end and old != new)
                            for i, (old, new, home) in enumerate(zip(actual, predicted, candidate.home, strict=True)))
    outside = sum(actual[lift:begin]) + sum(actual[end:])
    return Trial(second, held, returned, len(points), start.decision, gap, len(tap),
                 peak, max(f.screen_peak for f in tap), sum(actual[begin:end]), outside, projected, other_changes)


def trials(path):
    segments = list(starts_from_log(path, expected="follow-pairs"))
    if len(segments) != 2 * len(SECOND_CONTACT):
        raise ValueError("expected one fresh reference and one held start per trial")
    return [analyze(start, frames, second)
            for second, (start, frames) in zip(SECOND_CONTACT, segments[1::2], strict=True)]


def matched(rows):
    """Keep the assigned pairs. Never substitute a better match from another round."""
    for i in range(0, len(rows), 2):
        a, b = rows[i:i + 2]
        if not isinstance(a, Trial) or not isinstance(b, Trial):
            continue
        if near(a.held, b.held) and near(a.returned, b.returned):
            yield (b, a) if a.second else (a, b)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    rows = trials(parser.parse_args().log)
    for n, (second, row) in enumerate(zip(SECOND_CONTACT, rows, strict=True), 1):
        print(n, "bottom" if second else "control", row)
    for i in range(0, len(rows), 2):
        if not list(matched(rows[i:i + 2])):
            print("Excluded pair", i // 2 + 1, "(see trial reasons or check peak separation)")
    pairs = list(matched(rows))
    print(f"{len(pairs)}/{len(rows) // 2} matched pairs")
    for label, group in zip(("Control", "Bottom"), zip(*pairs, strict=True)):
        print(label, "detected", sum(t.reports > 0 for t in group), "of", len(group),
              "outside scans", sum(t.outside for t in group))
    comparable = [p for p in pairs if all(t.projected is not None for t in p)]
    print(len(comparable), "pairs with comparable replay")
    for label, group in zip(("Control", "Bottom"), zip(*comparable, strict=True)):
        print(label, "detected", sum(t.reports > 0 for t in group),
              "projected", sum(t.projected > 0 for t in group),
              "other changed scans", sum(t.other_changes for t in group))


if __name__ == "__main__":
    main()
