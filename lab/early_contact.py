"""Experiment 84. Can one early screen report prevent a later retap?"""

from dataclasses import dataclass

from lab.baseline import starts
from lab.centered_retaps import Sample, peak_channels
from lab.coordinates import THRESHOLD
from lab.home import BOTTOM_ROW
from lab.lift_replay import project_with
from lab.recovery import CLOSED
from lab.retap_coverage import target
from lab.short_gap import model, replay, wide_tap


def pulse(start, frames, scan, level=THRESHOLD):
    """Add one remote screen electrode for one scan. Keep Home last."""
    if 0 in start.channels or start.channels[-1] != 140:
        raise ValueError("need an unrecorded bottom row and separate Home")
    if not frames[0].scan <= scan <= frames[-1].scan:
        raise ValueError("pulse outside recording")
    rule = model((0,) + start.channels, frames[0].scan - 1)
    rows = (Sample(f.scan, (level if f.scan == scan else 0,) + f.samples) for f in frames)
    return project_with(rows, rule, start.width + 1)


def controls():
    """Test the first bottom report alone, without copying subsequent reports."""
    for log in ("lift-control-a4", "lift-control-repeat-a4"):
        for number, (start, frames) in enumerate(list(starts(log))[1::2], 1):
            local = replay(start, frames)
            edge = [f for f in frames if isinstance(f.point, tuple) and f.point[1] >= BOTTOM_ROW]
            if any(local.screen) or any(local.home) or local.state in (0, CLOSED):
                raise ValueError("expected a quiet local correction")
            if edge:
                first = edge[0]
                if first.scan != start.decision or start.rule.state != CLOSED or not first.down:
                    raise ValueError("unexpected closure timing")
                result = pulse(start, frames, first.scan, first.screen_peak)
                if result.state != CLOSED or any(result.shifts) or sum(result.screen) != 1:
                    raise ValueError("first bottom report did not isolate closure")
            elif local.state != start.rule.state or local.shifts != tuple(start.rule.shift):
                raise ValueError("control correction mismatch")
            yield log, number, local.state, edge


@dataclass(frozen=True)
class Retap:
    held: int
    returned: frozenset[int]
    scans: int
    ordinary: int
    early: int
    peak: int
    early_peak: int


def compare(start, frames):
    begin, end = wide_tap(frames)
    tap = frames[begin:end]
    original = replay(start, frames)
    if (original.state != start.rule.state or original.shifts != tuple(start.rule.shift)
            or original.screen != tuple(f.screen_peak >= THRESHOLD for f in frames)
            or original.home != tuple(f.home for f in frames)
            or original.peaks[begin:end] != tuple(f.screen_peak for f in tap)):
        raise ValueError("recorded controller and ordinary replay disagree")

    # Intervene during the original hold, well before the reference tap.
    if not frames[0].down or any(original.screen[:begin]) or any(original.home):
        raise ValueError("expected an unreported initial hold")
    early = pulse(start, frames, frames[0].scan)
    if early.state != CLOSED or any(early.shifts) or any(early.home):
        raise ValueError("expected closure without corrections or Home")
    held = target(start)
    if held is None:
        raise ValueError("incomplete startup neighborhood")
    peak = max(f.peak for f in tap)
    returned = frozenset(c for f in tap if f.peak == peak for c in peak_channels(start, f))
    return Retap(held, returned, len(tap), sum(original.screen[begin:end]),
                 sum(early.screen[begin:end]), max(original.peaks[begin:end]),
                 max(early.peaks[begin:end]))


def retaps():
    for log in ("follow-touch-a4", "centered-retaps-a4"):
        for number, (start, frames) in enumerate(list(starts(log))[1::2], 1):
            yield log, number, compare(start, frames)


def main():
    for log, number, local, edge in controls():
        if edge:
            print(log, number, "local correction", local, "closed at", edge[0].scan,
                  "first peak", edge[0].screen_peak, "bottom reports", len(edge))
    print("Recording Trial Held Return Scans Ordinary Early Peak EarlyPeak")
    rows = list(retaps())
    for log, number, r in rows:
        print(log, number, r.held, sorted(r.returned), r.scans, r.ordinary, r.early, r.peak, r.early_peak)
    for label, group in (("All", [r for _, _, r in rows]),
                         ("Same electrode", [r for _, _, r in rows if r.held in r.returned])):
        print(f"{label}: {len(group)} retaps, detected {sum(r.ordinary > 0 for r in group)}"
              f" -> {sum(r.early > 0 for r in group)}, "
              f"active scans {sum(r.ordinary for r in group)} -> {sum(r.early for r in group)}"
              f" of {sum(r.scans for r in group)}")


if __name__ == "__main__":
    main()
