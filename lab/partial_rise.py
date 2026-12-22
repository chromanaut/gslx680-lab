"""Experiment 106. Keep the last clear scan after a partial rise."""

from dataclasses import replace
from itertools import combinations
from typing import NamedTuple

from lab.coordinates import THRESHOLD
from lab.distant_recovery import Distant
from lab.guarded_retaps import grid_recordings
from lab.home_neighbor import CASES, CELLS
from lab.home_pause import history, pulse, rebound, trials
from lab.retap_confirm import inject
from lab.retap_home import Trial
from lab.retap_reference import Reference
from lab.retap_rise_only import proposals_with_home, tap_counts
from lab.retap_rises import totals


GROUPS = (*combinations(CELLS, 3), CELLS)


class Window(NamedTuple):
    cells: tuple[int, ...]
    scan: int
    length: int
    reports: tuple[int, int]
    tap: tuple[int, int] | None


def step(rules, samples, screen, extra, paused):
    return tuple(rule.step(samples, screen, extra, require_neighbor=paused) for rule in rules)


def replay(channels, frames):
    """Use the every-scan check from experiment 105 for both histories."""
    width = len(channels) - (channels[-1] == 140)
    rules = Reference(True), Reference(True, retain_partial=True)
    stream = proposals_with_home(channels, frames, pause_home=True)
    return [step(rules, f.samples[:width], *proposal)
            for f, proposal in zip(frames, stream, strict=True)]


def windows(t):
    """Return the same cells to zero for one to three consecutive quiet scans."""
    frames = pulse(t, t.lift - 1, 1)
    begin, end = t.tap
    proposals = list(proposals_with_home(t.start.channels, frames, pause_home=True))
    distant = Distant(t.start.channels, frames[0].scan - 1, pause_home=True)
    rules = Reference(True), Reference(True, retain_partial=True)
    for i, f in enumerate(frames):
        if distant.state and f.scan > distant.state + 1 and not begin <= i < end:
            # Corrections are final. Each group still crosses threshold on
            # the distant path, so only the two reference histories can change.
            shifts = {c: v for c, v in enumerate(distant.shift) if v}
            if not proposals[i][2] or tuple(shifts) != CELLS:
                raise ValueError("expected four corrections following Home")
            stop = begin if i < begin else len(frames)
            for cells in GROUPS:
                copies = tuple(replace(rule) for rule in rules)
                for length, reports in disturbed(copies, frames[i:min(i + 3, stop)], shifts, cells):
                    tap = None
                    if i + length == begin:
                        tap = follow(copies, frames, proposals, begin, end)
                    yield Window(cells, f.scan, length, reports, tap)
        step(rules, f.samples[:140], *proposals[i])
        distant.step(f.scan, f.samples)


def disturbed(rules, frames, shifts, cells, *, require_neighbor=True):
    """Each longer run continues from the preceding simulated decision."""
    counts = [0, 0]
    for length, f in enumerate(frames, 1):
        raw = dict(enumerate(f.samples[:140])) | dict.fromkeys(cells, 0)
        if max(raw.values()) >= THRESHOLD or max(shifts[c] for c in cells) < THRESHOLD:
            raise ValueError("expected a corrected peak only")
        row = step(rules, tuple(raw.values()), False, (raw, shifts, False), require_neighbor)
        for k, active in enumerate(row):
            counts[k] += active
        yield length, tuple(counts)


def follow(rules, frames, proposals, begin, end):
    """Score the tap after a disturbance ending immediately before it."""
    rows = [step(rules, frames[i].samples[:140], *proposals[i]) for i in range(begin, end + 1)]
    if any(rows[-1]):
        raise ValueError("delayed release")
    return tap_counts(rows, (0, end - begin))


def paired_frames(t, cells, length, *, home=True):
    """Disturb both sides of the tap without resetting its reference at lift."""
    frames = pulse(t, t.lift - 1, 1) if home else t.frames.copy()
    begin, end = t.tap
    for i in (*range(begin - length, begin), *range(end, end + 3)):
        frames[i] = inject(t.start, frames[i], dict.fromkeys(cells, 0))
    return frames


def paired(t, cells, length, *, home=True, model=replay):
    frames = paired_frames(t, cells, length, home=home)
    begin, end = t.tap
    rows = model(t.start.channels, frames)
    early = tuple(map(sum, zip(*rows[begin - length:begin], strict=True)))
    late = tuple((frames[i].scan, rows[i]) for i in range(end, len(rows)) if any(rows[i]))
    return early, tap_counts(rows, t.tap), late


def main():
    print("Starts, overlaps, overlap scans, Home, simultaneous", history(model=replay))
    results = {}
    sweep = []
    for args in grid_recordings():
        t = Trial(*args)
        if args[:2] in CASES:
            runs = list(windows(t))
            sweep.extend(runs)
            for w in runs:
                if any(w.reports):
                    print("Active window", t.exp, w)
                if w.tap is None:
                    continue
                early, counts, late = paired(t, w.cells, w.length)
                if (early, counts) != (w.reports, w.tap):
                    raise ValueError("pre-tap window disagrees with full replay")
                if late:
                    print("Delayed release", t.exp, w.cells, w.length, late)
                if w.length == 1:
                    for center in (False, True):
                        scan, early, counts = rebound(t, center, w.cells, model=replay)
                        if (scan, early, counts) != (w.scan, w.reports, w.tap):
                            raise ValueError("single return disagrees with full replay")
        for label, counts in trials(t, model=replay, score=tap_counts):
            results.setdefault(label, []).append(counts)
    print("Cells, duration, windows, active windows, retaps (taps, scans)")
    for size in (3, 4):
        for length in (1, 2, 3):
            rows = [w for w in sweep if len(w.cells) == size and w.length == length]
            active = [n for n, _ in totals(w.reports for w in rows)]
            print(size, length, len(rows), active, totals(w.tap for w in rows if w.tap is not None))
    print("Previous and partial (taps, scans)")
    for label, rows in results.items():
        print(label, totals(rows))


if __name__ == "__main__":
    main()
