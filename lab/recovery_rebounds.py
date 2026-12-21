"""Experiment 88. Neighbor support for reports restored after distant contact."""

from dataclasses import dataclass
from itertools import combinations

from lab.coordinates import NOISE, THRESHOLD
from lab.distant_recovery import Distant, edge_runs
from lab.held import SECOND_CONTACT
from lab.pause_recovery import held, with_edge
from lab.peaks import NEIGHBORS
from lab.recovery import CLOSED
from lab.second_contact import BOTTOM, analyze
from lab.short_gap import wide_tap


def support(levels):
    """Count neighbors contributing positive centroid weight at one eligible peak."""
    best = -1
    for c, v in levels.items():
        if v >= THRESHOLD:
            near = NEIGHBORS[c]
            if not all(j in levels for j in near):
                raise ValueError("incomplete peak neighborhood")
            best = max(best, sum(levels[j] > NOISE for j in near))
    return best


def groups(shifts, size):
    """Distinct groups around a shifted electrode that can trigger at raw zero."""
    for group in combinations(shifts, size):
        if any(shifts[c] >= THRESHOLD and all(j == c or j in NEIGHBORS[c] for j in group)
               for c in group):
            yield group


@dataclass(frozen=True)
class Result:
    active: tuple[int, ...]  # current, distant, one neighbor, two neighbors
    quiet: int
    quiet_peak: int
    margin: int | None
    max_step: int | None
    injected: tuple[tuple[int, ...], ...]  # one, two and three simultaneous returns to zero


def measure(start, frames, tap, peaks):
    """Keep the tap interval fixed and perturb only independent quiet samples."""
    begin, end = tap or (len(frames), len(frames))
    base, _, restored = edge_runs(start, frames, peaks)
    if base.state != CLOSED or not peaks or max(peaks) >= frames[0].scan + begin:
        raise ValueError("expected early closure before tap")
    if any(base.home) or any(restored.home):
        raise ValueError("unexpected Home report")

    channels = start.channels[:start.width]
    rule = Distant((0,) + start.channels, frames[0].scan - 1)
    active = [0] * 4
    injected = [[0] * 3 for _ in range(3)]
    quiet = peak = 0
    margins, steps = [], []
    previous = None
    for i, row in enumerate(with_edge(start, frames, peaks)):
        # Read the shifts before stepping. A tap on the follow-up scan
        # cannot use a correction added at the end of that scan.
        shifts = rule.shift[1:-1]
        decision = rule.state
        rule.step(row.scan, row.samples)
        if not begin <= i < end:
            expected = row.scan in peaks
            if (base.peaks[i] >= THRESHOLD) != expected or (restored.peaks[i] >= THRESHOLD) != expected:
                raise ValueError("unexpected activity outside tap")
            if decision in (0, CLOSED) or row.scan <= decision + 1:
                continue
            if frames[i].down:
                raise ValueError("reference contact in quiet window")
        levels = {c: v + shift for c, v, shift in zip(channels, frames[i].samples[:-1], shifts, strict=True)}
        if max(0, *levels.values()) != restored.peaks[i]:
            raise ValueError("different corrected screen peak")

        if begin <= i < end:
            # Always preserve ordinary reports, even with weak neighbors.
            ordinary = base.peaks[i] >= THRESHOLD
            previous = None
            active[0] += ordinary
            if ordinary:
                for n in range(1, 4):
                    active[n] += 1
            else:
                neighbors = support(levels)
                for n in range(3):
                    active[n + 1] += neighbors >= n
            continue

        quiet += 1
        peak = max(peak, restored.peaks[i])
        corrected = {c: v for c, v in zip(channels, shifts, strict=True) if v}
        margins.extend(THRESHOLD - levels[c] for c in corrected)
        if previous is not None:
            steps.extend(levels[c] - previous[c] for c in corrected)
        previous = levels
        for size, counts in enumerate(injected, 1):
            for group in groups(corrected, size):
                # Raw zero plus the frozen shift, for this sample only.
                neighbors = support(levels | {c: corrected[c] for c in group})
                for n in range(3):
                    counts[n] += neighbors >= n
    return Result(tuple(active), quiet, peak, min(margins, default=None),
                  max(steps, default=None), tuple(map(tuple, injected)))


def lite():
    for n, ((start, frames), second) in enumerate(
            zip(held("second-contact-a4lite"), SECOND_CONTACT, strict=True), 1):
        if not second:
            continue
        trial = analyze(start, frames, second)
        if isinstance(trial, str) or trial.projected is None:
            raise ValueError("expected a verified bottom trial")
        peaks = {f.scan: f.screen_peak for f in frames if f.point and f.point[1] >= BOTTOM}
        result = measure(start, frames, wide_tap(frames), peaks)
        if result.active[:2] != (trial.reports, trial.projected):
            raise ValueError("changed Lite replay")
        yield n, result


def lifts():
    for n, (start, frames) in enumerate(held("lift-control-a4"), 1):
        peaks = {f.scan: f.screen_peak for f in frames if f.point and f.point[1] >= BOTTOM}
        if peaks:
            yield n, measure(start, frames, None, peaks)


def marked():
    for name in ("follow-touch-a4", "centered-retaps-a4"):
        for n, (start, frames) in enumerate(held(name), 1):
            tap = wide_tap(frames)
            # The first recording also contains a later, separate hold.
            yield name, n, measure(start, frames[:tap[1] + 24], tap, {frames[0].scan: THRESHOLD})


def totals(rows):
    for size in range(3):
        yield tuple(sum(r.injected[size][n] for r in rows) for n in range(3))


def main():
    print("Active scans: current, distant, one neighbor, two neighbors")
    print("Injected reports: distant, one neighbor, two neighbors")
    for label, runs in (("Lite", lite()), ("Marked lift", lifts())):
        rows = dict(runs)
        for n, r in rows.items():
            print(label, n, r)
        print(label, "single, pair, triple", *totals(rows.values()))
    rows = list(marked())
    for name, n, r in rows:
        print(name, n, r.active)
    for group in zip(*(r.active for _, _, r in rows), strict=True):
        print("Marked A4", sum(x > 0 for x in group), "taps,", sum(group), "scans")


if __name__ == "__main__":
    main()
