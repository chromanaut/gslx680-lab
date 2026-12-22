"""Experiment 109. Measure natural post-lift movement against simulated returns."""

from collections import defaultdict
from itertools import combinations
from typing import NamedTuple

from lab.coordinates import THRESHOLD
from lab.distant_recovery import Distant
from lab.guarded_retaps import ScreenPause, grid_recordings
from lab.pause_recovery import held
from lab.peaks import NEIGHBORS
from lab.retap_timing import rises
from lab.second_contact import BOTTOM
from lab.short_gap import wide_tap


class Margin(NamedTuple):
    distance: int
    shared: float
    closest: tuple[int, ...]
    values: tuple[int, ...]


class Reading(NamedTuple):
    trial: str
    scan: int
    phase: str
    peak: int | None
    triples: Margin | None
    quads: Margin | None


def recordings():
    for exp, n, start, frames, _, lift, tap in grid_recordings():
        yield "Lite", f"{exp}/{n}", start, frames, lift, tap
    for log in ("follow-touch-a4", "centered-retaps-a4", "lift-control-a4", "lift-control-repeat-a4"):
        for n, (start, frames) in enumerate(held(log), 1):
            lift = next(i for i, f in enumerate(frames) if not f.down)
            if log.startswith("lift-control"):
                tap = (len(frames),) * 2
            else:
                tap = wide_tap(frames)
                # Exclude the separate gentle hold in follow-touch.
                frames = frames[:tap[1] + 24]
            if any(f.down != (tap[0] <= i < tap[1]) for i, f in enumerate(frames) if i >= lift):
                raise ValueError("unexpected reference contact")
            yield "A4", f"{log.removesuffix('-a4')}/{n}", start, frames, lift, tap


def phase(i, tap):
    begin, end = tap
    if begin == end:
        return "no tap"
    if begin - 3 <= i < begin:
        return "lead"
    if begin <= i < end:
        return "tap"
    if end <= i < end + 3:
        return "release"
    return "quiet"


def groups(shifts, size):
    """Keep groups that could create a corrected peak and its physical neighbors."""
    for group in combinations(shifts, size):
        peak = max(group, key=lambda c: (shifts[c], -c))
        if shifts[peak] >= THRESHOLD and all(c == peak or c in NEIGHBORS[peak] for c in group):
            yield group


def margins(raw, changes, candidates):
    """Find the closest group to raw zero and the strongest shared rise independently."""
    if not candidates:
        return None
    nearest = min((max(abs(raw[c]) for c in group), group) for group in candidates)
    shared = max(min(change[c] for c in group) for change in changes for group in candidates)
    distance, cells = nearest
    return Margin(distance, shared, cells, tuple(raw[c] for c in cells))


def readings(name, start, frames, lift, tap):
    channels = start.channels[:start.width]
    baseline = frames[0].scan - 1
    distant = Distant(start.channels, baseline)
    nearby = ScreenPause(start.channels, baseline)
    prior_edge = start.width == 40 and tap[0] == tap[1] and any(
        isinstance(f.point, tuple) and f.point[1] >= BOTTOM for f in frames[:lift])
    for i, f in enumerate(frames):
        if i >= lift:
            # In these recordings the nearby path contains every distant shift.
            # Use its wider set once, including corrections the controller skipped.
            if any(d and d != n for d, n in zip(distant.shift, nearby.shift, strict=True)):
                raise ValueError("incompatible correction paths")
            shifts = {c: v for c, v in zip(channels, nearby.shift[:start.width], strict=True) if v}
            if any(not set(NEIGHBORS[c]).issubset(channels) for c in shifts):
                raise ValueError("incomplete neighborhood")
            raw = dict(zip(channels, f.samples[:start.width], strict=True))
            peak = max((raw[c] + v for c, v in shifts.items()), default=None)
            changes = [rises(channels, raw.values(), frames[j].samples[:start.width])
                       for j in range(max(lift, i - 3), i)]
            label = "prior edge" if prior_edge else phase(i, tap)
            yield Reading(name, f.scan, label, peak,
                          margins(raw, changes, list(groups(shifts, 3))),
                          margins(raw, changes, list(groups(shifts, 4))))
        for rule in (distant, nearby):
            rule.step(f.scan, f.samples)


def collect():
    data = defaultdict(list)
    for device, name, start, frames, lift, tap in recordings():
        for row in readings(name, start, frames, lift, tap):
            data[device, row.phase].append(row)
    return data


def main():
    for key, rows in collect().items():
        active = [row for row in rows if row.peak is not None]
        print(*key, "scans", len(rows), "with correction", len(active),
              "peak", max((r.peak for r in active), default=None),
              "at threshold or higher", sum(r.peak >= THRESHOLD for r in active))
        for field in ("triples", "quads"):
            eligible = [r for r in active if getattr(r, field)]
            if eligible:
                near = min(eligible, key=lambda r: getattr(r, field).distance)
                rise = max(eligible, key=lambda r: getattr(r, field).shared)
                m = getattr(near, field)
                print(" ", field, len(eligible), "closest", m.distance, near.trial, near.scan,
                      m.closest, m.values, "max shared rise", getattr(rise, field).shared,
                      rise.trial, rise.scan)


if __name__ == "__main__":
    main()
