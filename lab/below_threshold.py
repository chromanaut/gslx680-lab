"""Experiment 115. Recover a rise that began one scan below threshold."""

from collections import deque

from lab.combined_recovery import compare
from lab.coordinates import NOISE, THRESHOLD
from lab.no_retap import prepare, recordings
from lab.peaks import NEIGHBORS
from lab.retap_confirm import inject
from lab.retap_reference import Reference
from lab.retap_rise_only import proposals_with_home
from lab.retap_rises import checks
from lab.retap_timing import rises


RULES = ("Five", "Guard", "Retry", "Onset", "Continuing", "Two")


def peak(raw, shifts):
    return max(raw, key=lambda c: (raw[c] + shifts[c], -c))


def support(anchor, previous, extra):
    """The same corrected peak must already have support on the preceding scan."""
    raw, shifts, _ = extra
    c = peak(raw, shifts)
    before = dict(zip(raw, previous, strict=True))
    if peak(before, shifts) != c or not THRESHOLD - NOISE <= before[c] + shifts[c] < THRESHOLD:
        return False, 0
    change = rises(raw, previous, anchor)
    near = [j for j in NEIGHBORS[c] if j in raw]
    neighbors = sorted((change[j] for j in near), reverse=True)
    if not checks(change[c], neighbors)[1]:
        return False, 0
    witnesses = [j for j in near if not shifts[j] and change[j] >= 24]
    crossing = rises(raw, raw.values(), previous)
    return bool(witnesses), sum(crossing[j] >= 24 for j in witnesses)


def replay(start, frames):
    """Try one older reference only when Guard rejects a new crossing."""
    guard = Reference(True, distant_limit=24)
    clear = deque(maxlen=2)
    retry = None
    supported, continuing = False, 0
    last = frames[0].scan - 1
    deadline = last + 1024
    rows = []
    stream = proposals_with_home(start.channels, frames, pause_home=True)
    for f, (ordinary, extra, paused) in zip(frames, stream, strict=True):
        samples = f.samples[:start.width]
        accepted = guard.step(samples, ordinary, extra, require_neighbor=paused)
        if f.scan != last + 1 or f.scan > deadline:
            clear.clear()
            retry = None
        last = f.scan
        if extra is None or accepted:
            retry = None
        elif len(clear) == 2:
            retry = Reference(False, clear[0], distant_limit=24)
            supported, continuing = support(*clear, extra)
        if retry and not retry.step(samples, ordinary, extra, require_neighbor=paused):
            retry = None
        rows.append((ordinary, accepted, accepted or retry is not None,
                     accepted or (retry is not None and supported),
                     accepted or (retry is not None and continuing >= 1),
                     accepted or (retry is not None and continuing >= 2)))
        if ordinary or extra is not None:
            clear.clear()
        else:
            clear.append(samples)
    return tuple(zip(*rows, strict=True))


def ramps(*, model=replay):
    """Impose the marked tap's first two peak levels on a quiet Lite lift."""
    trial = next(t for t in recordings() if (t.exp, t.number) == (94, 5))
    for home in (False, True):
        control = prepare(trial, home)
        first = control.first
        if set(control.shifts) != {62, 67, 72, 77}:
            raise ValueError("expected four corrected electrodes")
        offset = max(control.shifts.values())
        for count, initial, later in ((1, 0, 0), (1, 0, 64), (1, 32, 32), (1, 64, 64),
                                      (1, 32, 64), (2, 32, 64)):
            frames = control.frames.copy()
            for i, level in enumerate((152, 196, 196, 196), first):
                values = dict.fromkeys(control.shifts, level - offset)
                for c in (57, 52)[:count]:
                    values[c] = frames[i].samples[c] + (initial if i == first else later)
                frames[i] = inject(trial.start, frames[i], values)
            columns = model(trial.start, frames)
            if any(any(s[trial.lift:first + 1]) or any(s[first + 4:]) for s in columns):
                raise ValueError("activity outside the three above-threshold scans")
            yield home, count, initial, later, tuple(sum(s[first + 1:first + 4]) for s in columns)


def main():
    # Count differences over entire recordings, including unscored intervals.
    changed = dict.fromkeys(RULES[2:], 0)

    def audit(start, frames):
        columns = replay(start, frames)
        for name, column in zip(changed, columns[2:], strict=True):
            changed[name] += sum(a != b for a, b in zip(columns[1], column, strict=True))
        return columns

    compare(audit, RULES)
    print("Changed scans against Guard before ramps", changed)
    print("Home, neighbors, first and later changes, false scans", *RULES)
    for home, count, initial, later, counts in ramps():
        print(home, count, initial, later, *counts)


if __name__ == "__main__":
    main()
