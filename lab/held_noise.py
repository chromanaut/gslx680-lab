"""Experiment 95. Replay shared screen offsets through held-start recovery."""

from dataclasses import dataclass

from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.common_mode import subtract
from lab.coordinates import THRESHOLD, centroid
from lab.distant_recovery import Distant
from lab.grid_recovery import center_contact
from lab.held import BEFORE_SECOND, GRID_RETAPS, GRID_TAP_DELAY, SECOND_WINDOW
from lab.paths import EXAMPLES
from lab.peaks import NEIGHBORS, local_peaks
from lab.recovery import CLOSED
from lab.second_contact import BOTTOM
from lab.view import load


# In "reports", only detection sees the adjusted grid. Recovery sees raw samples.
MODES = {"raw": 0, "reports": 1, "quarter": 0.25, "half": 0.5, "full": 1}


def adjust(row, mode):
    if len(row) != 141:
        raise ValueError("expected 140 screen cells and Home")
    return subtract(row, strength=MODES[mode])


def replay(frames, mode):
    rule = Distant(tuple(range(141)), frames[0].scan - 1)
    for f in frames:
        row = adjust(f.samples, mode)
        values = [x + y for x, y in zip(row, rule.shift, strict=True)]
        rule.step(f.scan, f.samples if mode == "reports" else row)
        yield f.scan, values, rule.state


@dataclass(frozen=True)
class Result:
    placement: tuple[int, ...]
    bottom: tuple[int, ...]
    hold: tuple[int, ...]
    retap: tuple[int, ...]
    outside: tuple[int, ...]
    home: tuple[int, ...]
    decision: int

    @property
    def hold_runs(self):
        """Count contiguous runs of non-bottom reports before lift."""
        return sum(i == 0 or scan != self.hold[i - 1] + 1 for i, scan in enumerate(self.hold))


def bottom_point(values, c):
    return centroid(values, c)[1] >= BOTTOM


def compare(placement, start, frames, retap):
    # Freeze all scoring windows against the original untouched reference.
    center, down = center_contact(start, frames)
    region = (center,) + NEIGHBORS[center]
    lift = down.index(False)
    tap = [f.scan for f, active in zip(frames[lift:], down[lift:], strict=True) if active]
    cue = BEFORE_SECOND + SECOND_WINDOW + GRID_TAP_DELAY
    if bool(tap) != retap or (tap and (tap[0] < frames[cue].scan or tap[-1] - tap[0] + 1 != len(tap))):
        raise ValueError("expected one uninterrupted return on cued trials only")
    bottom = []
    for f in frames[:lift]:
        ref = reference_values(start, f)
        if any(bottom_point(ref, c) for c in local_peaks(ref)):
            bottom.append(f.scan)

    results = {}
    for mode in MODES:
        placed = tuple(i for i, v, _ in replay(placement, mode) if max(v[:140]) >= THRESHOLD)
        second, held, detected, outside, home = [], [], [], [], []
        for frame, (scan, values, decision) in zip(frames, replay(frames, mode), strict=True):
            if start.distant and mode == "raw":
                if (max(0, *values[:140]) != frame.screen_peak
                        or (values[140] >= THRESHOLD) != frame.home):
                    raise ValueError(f"raw replay disagrees with the controller at scan {scan}")
            if values[140] >= THRESHOLD:
                home.append(scan)
            peaks = local_peaks(values)
            if not peaks:
                continue
            if scan < frames[lift].scan:
                locations = [bottom_point(values, c) for c in peaks]
                if any(locations):
                    second.append(scan)
                if not all(locations):
                    held.append(scan)
            else:
                if scan in tap and peaks[0] in region:
                    detected.append(scan)
                if scan not in tap or any(c not in region for c in peaks):
                    outside.append(scan)
        results[mode] = Result(placed, tuple(second), tuple(held), tuple(detected),
                               tuple(outside), tuple(home), decision)
    if results["raw"].bottom != tuple(bottom):
        raise ValueError("raw bottom reports disagree with untouched reference")
    return tuple(tap), results


def trials():
    for experiment, name in ((90, "grid-lifts-a4lite"), (94, "distant-lifts-a4lite")):
        segments = list(starts(name))
        for n, ((_, placement), (start, frames), retap) in enumerate(
                zip(segments[::2], segments[1::2], GRID_RETAPS, strict=True), 1):
            yield experiment, n, *compare(placement, start, frames, retap)


def idle():
    for name in ("grid-idle-a4lite", "distant-idle-a4lite", "distant-lifts-idle-a4lite"):
        for start, frames in starts(name):
            for mode in MODES:
                for scan, values, state in replay(frames, mode):
                    if max(values) >= THRESHOLD or state != (CLOSED if scan > start.rule.last_scan else 0):
                        raise ValueError(f"{name} {mode} activity on scan {scan}")
            yield len(frames)


def onsets():
    for name in ("two-finger-touch", "controller"):
        for _, scan, _, _, _, _, row in load(EXAMPLES / f"{name}.log.gz"):
            peaks = {mode: max(adjust(row, mode)[:140]) for mode in MODES}
            if min(peaks.values()) < THRESHOLD <= max(peaks.values()):
                yield name, scan, peaks


def main():
    rows = list(trials())
    print("Reference retap scans", sum(len(tap) for _, _, tap, _ in rows))
    fields = ("placement", "bottom", "hold", "retap", "outside", "home")
    print("Mode", *fields, "hold runs", sep=" | ")
    for mode in MODES:
        runs = [results[mode] for _, _, _, results in rows]
        totals = [sum(len(getattr(run, field)) for run in runs) for field in fields]
        print(mode, *totals, sum(run.hold_runs for run in runs), sep=" | ")
    print("Changes from raw by experiment, round and mode")
    for exp, n, _, results in rows:
        raw = results["raw"]
        for mode, run in results.items():
            for field in fields:
                old, new = set(getattr(raw, field)), set(getattr(run, field))
                if old != new:
                    print(exp, n, mode, field, "lost", sorted(old - new), "added", sorted(new - old))
            if raw.decision != run.decision:
                print(exp, n, mode, "decision", raw.decision, "->", run.decision)
    print("Clear idle and reference scans per mode", sum(idle()))
    for name, scan, peaks in onsets():
        print(name, scan, peaks)


if __name__ == "__main__":
    main()
