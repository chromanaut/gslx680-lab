"""Compare lift corrections on the recorded center rows, plus Home where available."""

from dataclasses import dataclass
from itertools import groupby

from lab.baseline import runs
from lab.coordinates import GRID, NOISE, THRESHOLD
from lab.recovery import Recovery


RETAPS = ("recovery-window", "six-window", "join-window", "five-window",
          "short-retaps-a4", "short-retaps-a4-repeat", "second-retaps-a4")
OVERLAPS = ("combined-touch", "lite-combined-touch", "lite-combined-center")
IDLE = ("six-idle", "join-idle", "five-idle", "combined-idle", "lite-combined-idle",
        "short-idle-a4", "second-idle-a4")


def adjacent(i, j):
    # Samples 0..19 are channels 60..79. Adjacent columns interleave two banks.
    y, x = divmod(GRID.index(60 + i), 10)
    row, col = divmod(GRID.index(60 + j), 10)
    return max(abs(row - y), abs(col - x)) == 1


class Candidate(Recovery):
    def __init__(self, channels, baseline, span=NOISE, local=False):
        super().__init__(channels, stable=5, window=1024, join=True, baseline=baseline,
                         bezel=20 if channels == 21 else None)
        self.span = span
        self.local = local

    def changes(self):
        if self.local and self.state:
            return super().changes()
        if not self.local:
            return self.stable_changes(self.span)
        return self.expand(list(super().changes()), self.span)

    def expand(self, strict, span):
        witnesses = [i for i, s in enumerate(strict[:20]) if s]
        # Never advance the decision, relax Home or extend the follow-up scan.
        if len(witnesses) < 2:
            return strict
        expanded = strict.copy()
        for i, shift in enumerate(self.stable_changes(span)):
            if (i < 20 and shift and not strict[i]
                    and sum(adjacent(i, j) for j in witnesses) >= 2):
                expanded[i] = shift
        return expanded if sum(map(bool, expanded)) <= 12 else strict


@dataclass(frozen=True)
class Projection:
    state: int
    shifts: tuple[int, ...]
    peaks: tuple[int, ...]
    home: tuple[bool, ...]

    @property
    def screen(self):
        return tuple(p >= THRESHOLD for p in self.peaks)


def project(frames, span=NOISE, local=False):
    """Use only original deltas for decisions. A correction affects the next scan."""
    rule = Candidate(len(frames[0].samples), frames[0].scan - 1, span, local)
    return project_with(frames, rule, 20)


def project_with(frames, rule, width):
    peaks, home = [], []
    for f in frames:
        values = [d + s for d, s in zip(f.samples, rule.shift, strict=True)]
        rule.step(f.scan, f.samples)
        peaks.append(max(0, *values[:width]))
        home.append(len(values) > width and values[width] >= THRESHOLD)
    return Projection(rule.state, tuple(rule.shift), tuple(peaks), tuple(home))


def trials(names):
    for name in names:
        _, *starts = runs(name)
        for n, frames in enumerate(starts, 1):
            yield f"{name} {n}", frames, n == len(starts)


def intervals(frames, last):
    """Separate the tap from the 16 down scans that cue the next reset."""
    stop = len(frames) if last else len(frames) - 16
    if stop <= 0 or not all(f.down for f in frames[stop:]):
        raise ValueError("missing setup hold")
    groups = [(down, len(list(g))) for down, g in groupby(frames[:stop], lambda f: f.down)]
    pattern = [down for down, _ in groups]
    if pattern == [True, False]:
        return None, stop
    if pattern != [True, False, True, False] or groups[-1][1] < 24:
        raise ValueError("expected one hold, lift, retap and release")
    tap = groups[0][1] + groups[1][1]
    return (tap, tap + groups[2][1]), stop


def score(result, tap, stop):
    screen, home = result.screen, result.home
    active = [i for i, down in enumerate(screen[:stop]) if down]
    clean = None
    if tap:
        start, end = tap
        clean = bool(active and start <= active[0] and active[-1] < end
                     and len(active) == active[-1] - active[0] + 1 and not any(home[:stop]))
    hold = screen[stop:]
    return clean, sum(hold), sum(v for v, _ in groupby(hold))


def compare(retaps, overlaps, control, label, results):
    taps, holds, regions = {}, {}, []
    gained, lost = [], []
    decisions = shifts = home = 0
    paired = {name for name, _, _ in overlaps}
    for name, frames, last in retaps + overlaps:
        old = control[name]
        result = results[name]
        decisions += result.state != old.state
        shifts += result.shifts != old.shifts
        home += result.home != old.home
        for f, before, after in zip(frames, old.screen, result.screen, strict=True):
            if before != after:
                (gained if after else lost).append((name, f.scan))
        if name in paired:
            lift = next(f.scan for f in frames if not f.down and f.bezel < THRESHOLD)
            for f, screen, bezel in zip(frames, result.screen, result.home, strict=True):
                expected = (f.down, f.bezel >= THRESHOLD) if f.scan >= lift else (False, False)
                if (screen, bezel) != expected:
                    regions.append((name, f.scan))
        else:
            clean, points, segments = score(result, *intervals(frames, last))
            if clean is not None:
                taps[name] = clean
            if not last:
                holds[name] = (points, segments)
    missed = [k for k, ok in taps.items() if not ok]
    short = {k: v for k, v in holds.items() if v[0] < 16}
    print(f"{label}: {sum(taps.values())}/{len(taps)} clean, "
          f"{len(holds) - len(short)}/{len(holds)} full holds, "
          f"changed decisions/shifts/Home {decisions}/{shifts}/{home}, "
          f"screen +{len(gained)} -{len(lost)}, region errors {len(regions)}")
    print("  Missed or early:", missed, "region errors:", regions)
    for name, added in groupby(gained, lambda pair: pair[0]):
        print("  Additional scans:", name, [scan for _, scan in added])
    print("  Short holds after trial (scans, runs):", short)
    if lost:
        print("  Lost scans:", lost)


def main():
    retaps = list(trials(RETAPS))
    overlaps = list(trials(OVERLAPS))
    idle = [frames for name in IDLE for frames in runs(name)]
    bound = max(abs(v) for frames in idle for f in frames for v in f.samples)
    print(f"Idle: {len(idle)} starts, {sum(map(len, idle))} scans, max absolute delta {bound}")
    if bound >= THRESHOLD:
        raise ValueError("idle data requires per-scan replay")
    print(f"Screen/Home: {len(overlaps)} starts, {sum(len(f) for _, f, _ in overlaps)} scans")
    unresolved = [name for name, f, last in retaps if intervals(f, last)[0] is None]
    print("Excluded from tap score:", unresolved)
    control = {name: project(f) for name, f, _ in retaps + overlaps}
    compare(retaps, overlaps, control, f"global {NOISE}", control)
    for span in (65, 80, 96, 128):
        for local in (False, True):
            label = f"{'local' if local else 'global'} {span}"
            results = {name: project(f, span, local) for name, f, _ in retaps + overlaps}
            compare(retaps, overlaps, control, label, results)


if __name__ == "__main__":
    main()
