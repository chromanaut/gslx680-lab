"""Experiment 82. Measure the first scan after a four-scan screen proposal."""

from collections import defaultdict
from dataclasses import dataclass

from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD
from lab.four_scan import evidence, proposal, replace_tap
from lab.idle_rises import geometry, strongest_pair
from lab.lift_replay import RETAPS
from lab.peaks import NEIGHBORS
from lab.retap_continuation import cases
from lab.retap_timing import rises


@dataclass(frozen=True)
class Reading:
    scan: int
    complete: bool
    shared: float
    neighbor: float | None
    second: float | None
    peak: int
    reference: int
    two: bool


def measure(start, anchor, frame, shifts):
    """Use only adjacent shifted electrodes as possible peak and partner."""
    if frame.scan != anchor.scan + 1:
        raise ValueError("missing first scan after proposal")
    channels = start.channels[:start.width]
    shifted = {c for c, shift in zip(channels, shifts, strict=True) if shift}
    near = geometry(shifted)
    centers = [c for c in shifted if near[c]]
    if not centers:
        return None

    previous = anchor.samples[:start.width]
    raw = frame.samples[:start.width]
    change = rises(channels, raw, previous)
    complete = all(set(NEIGHBORS[c]).issubset(channels) for c in centers)
    # Maximize each statistic separately. A second neighbor must be at
    # the same center as the first. Never fill missing electrodes with zero.
    neighbors = [sorted((change[j] for j in NEIGHBORS[c] if j in change and j not in shifted),
                        reverse=True) for c in centers]
    first = max((row[0] for row in neighbors if row), default=None)
    second = max((row[1] for row in neighbors if len(row) >= 2), default=None)
    peak = max(0, *(v + d for v, d in zip(raw, shifts, strict=True)))
    two = any(rule == "Two" for rule, _, _ in evidence(channels, shifts, previous, raw))
    # Injected samples retain the source frame's labels. Recompute this peak.
    reference = max(reference_values(start, frame)[:start.width])
    return Reading(frame.scan, complete, strongest_pair(change, near), first, second, peak, reference, two)


def classify(frames, i):
    """Group by reference timing. The last clear scan may include finger approach."""
    if i < 3 or i + 2 >= len(frames):
        raise ValueError("incomplete proposal window")
    if any(f.down for f in frames[i-3:i+1]) or any(f.bezel >= THRESHOLD for f in frames[i-3:i+3]):
        raise ValueError("expected a clear screen during recovery and no bezel contact")
    if frames[i+1].down:
        return "Return"
    return "Before" if frames[i+2].down else "Clear"


def before_cue(name, frames, index):
    """Reconstruct the long-hold cue in held.window_trial independently of the tap label."""
    log, number = name.rsplit(" ", 1)
    if log not in RETAPS or int(number) <= 6 or index < 576:
        return False
    # The reader waits for 24 consecutive clear frames after the lift cue.
    streak = 0
    for f in frames[576:index]:
        streak = 0 if f.down else streak + 1
        if streak == 24:
            return False
    return True


def recorded(trials):
    groups = defaultdict(dict)
    skipped = {}
    waiting = {}
    for name, start, frames, _ in trials:
        decision = proposal(start, frames)
        if decision is None:
            skipped[name] = "no screen proposal"
            continue
        i, shifts = decision
        group = classify(frames, i)
        row = measure(start, frames[i], frames[i+1], shifts)
        if row is None:
            skipped[name] = "no adjacent pair"
            continue
        if row.reference != frames[i+1].peak:
            raise ValueError(f"{name}: reference peak mismatch")
        groups[group][name] = row
        if before_cue(name, frames, i + 1):
            waiting[name] = row
    return dict(groups), skipped, waiting


def simulated(start, frames, extra):
    trial, span = replace_tap(start, frames, -128, extra, 1)
    i, shifts = proposal(start, trial)
    if i + 1 != span.start:
        raise ValueError("expected injection immediately after proposal")
    return measure(start, trial[i], trial[i+1], shifts)


def main():
    trials = list(cases())
    groups, skipped, waiting = recorded(trials)
    print(len(trials), "recorded starts, excluded:", skipped)
    print("Group, scans, complete, max shared rise, max first/second neighbor rises, "
          "max projected peak, Two accepted")
    for group, readings in (("Clear", groups["Clear"]), ("Before", groups["Before"]),
                            ("Return", groups["Return"]), ("Before cue (subset)", waiting)):
        rows = readings.values()
        print(group, len(rows), sum(r.complete for r in rows), max(r.shared for r in rows),
              max(r.neighbor for r in rows if r.neighbor is not None),
              max(r.second for r in rows if r.second is not None),
              max(r.peak for r in rows), sum(r.two for r in rows))
    for name, row in groups["Return"].items():
        print(name, row)
    _, start, frames, _ = next(t for t in trials if t[0] == "centered 8")
    for extra in (142, 143):
        print("Injected", extra, simulated(start, frames, extra))


if __name__ == "__main__":
    main()
