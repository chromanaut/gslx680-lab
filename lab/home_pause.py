"""Experiment 104. Pause screen recovery while Home is down."""

from lab.coordinates import THRESHOLD
from lab.guarded_retaps import grid_recordings
from lab.lift_replay import OVERLAPS
from lab.pause_recovery import project
from lab.retap_confirm import inject
from lab.retap_continuation import cases
from lab.retap_home import Trial
from lab.retap_reference import Reference
from lab.retap_rise_only import proposals, score_rows
from lab.retap_rises import totals


def replay(channels, frames):
    """Compare closing and pausing, both with experiment 103's clear reference."""
    width = len(channels) - (channels[-1] == 140)
    columns = []
    for pause in (False, True):
        ref = Reference(True)
        stream = proposals(channels, frames, pause_home=pause)
        columns.append([ref.step(f.samples[:width], screen, extra)
                        for f, (screen, extra) in zip(frames, stream, strict=True)])
    return list(zip(*columns, strict=True))


def pulse(t, first, length, *, level=THRESHOLD, center=False):
    frames = t.raised(140, first, length, level)
    if center:
        for i in range(first, first + length):
            f = frames[i]
            frames[i] = inject(t.start, f, {t.center: max(f.samples[t.center], THRESHOLD)})
    home = project(frames, t.start.width, pause=False).home
    if any(h != (level >= THRESHOLD and first <= i < first + length)
           for i, h in enumerate(home)):
        raise ValueError("unexpected Home activity")
    return frames


def history(*, model=replay):
    """Check the policies on original starts, including recorded Home overlaps."""
    count = overlaps = scans = home = both = 0
    for name, start, frames, _ in cases():
        count += 1
        rows = model(start.channels, frames)
        if any(len(set(row)) != 1 for row in rows):
            raise ValueError(f"changed historical screen activity in {name}")
        if name.rsplit(" ", 1)[0] in OVERLAPS:
            overlaps += 1
            ordinary = project(frames, start.width, pause=False)
            if ordinary.home != tuple(f.home for f in frames) or ordinary.screen != tuple(row[0] for row in rows):
                raise ValueError(f"changed overlap reports in {name}")
            scans += len(frames)
            home += sum(ordinary.home)
            both += sum(h and s for h, s in zip(ordinary.home, ordinary.screen, strict=True))
    return count, overlaps, scans, home, both


def trials(t, *, model=replay, score=score_rows):
    """Compare each pulse with the same unmodified recording."""
    channels = t.start.channels
    begin, end = t.tap
    original = model(channels, t.frames)
    if any(len(set(row)) != 1 for row in original):
        raise ValueError("changed original grid recording")

    def check(first, length, *, center=False, level=THRESHOLD, control=False):
        frames = pulse(t, first, length, center=center, level=level)
        rows = model(channels, frames)
        for i, (before, row) in enumerate(zip(original, rows, strict=True)):
            if control or not begin <= i < end:
                expected = before[0] or (center and first <= i < first + length)
                if row != (expected,) * len(row):
                    raise ValueError(f"unexpected screen activity at scan {frames[i].scan}")
        return score(rows, t.tap)

    yield "Below threshold", check(t.lift - 1, 1, level=THRESHOLD - 1, control=True)
    for length in (1, 3):
        yield f"Home x{length}", check(t.lift - length, length)
        yield f"Home + center x{length}", check(t.lift - length, length, center=True)
    if begin < end:
        yield "Home at retap", check(begin, 1, control=True)
        for gap in (4, 5, 6):
            first = t.lift - 1
            yield f"Home until {gap} scans before retap", check(first, begin - gap - first)


def rebound(t, center, cells, *, model=replay):
    """Simulate one return to zero just before the reference tap."""
    frames = pulse(t, t.lift - 1, 1, center=center)
    begin, end = t.tap
    i = begin - 1
    frames[i] = inject(t.start, frames[i], dict.fromkeys(cells, 0))
    rows = model(t.start.channels, frames)
    return frames[i].scan, rows[i], tuple(map(sum, zip(*rows[begin:end], strict=True)))


def main():
    print("Starts, overlaps, overlap scans, Home, simultaneous", history())
    results = {}
    for args in grid_recordings():
        t = Trial(*args)
        for label, counts in trials(t):
            results.setdefault(label, []).append(counts)
        if (t.exp, t.number) in ((90, 6), (94, 3), (96, 6)):
            for center in (False, True):
                for cells in ((57, 62, 67), (52, 57, 62, 67)):
                    print("Return", t.exp, t.number, "center", center, "cells", len(cells),
                          "scan, early, tap scans", *rebound(t, center, cells))
    print("Close and pause (taps, scans)")
    for label, rows in results.items():
        print(label, totals(rows))


if __name__ == "__main__":
    main()
