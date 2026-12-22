"""Experiment 105. Require an independent rise after a Home-only pause."""

from dataclasses import replace
from itertools import combinations

from lab.coordinates import THRESHOLD
from lab.distant_recovery import Distant
from lab.guarded_retaps import grid_recordings
from lab.home_pause import history, pulse, rebound, trials
from lab.retap_confirm import inject
from lab.retap_home import Trial
from lab.retap_reference import Reference
from lab.retap_rise_only import proposals_with_home, tap_counts
from lab.retap_rises import totals


CELLS = (52, 57, 62, 67)
CASES = ((90, 6), (94, 3), (96, 6))


def step(rules, samples, screen, extra, paused):
    previous, guarded, onset = rules
    return (previous.step(samples, screen, extra),
            guarded.step(samples, screen, extra, require_neighbor=paused),
            onset.step(samples, screen, extra, require_neighbor=paused and not onset.active))


def replay(channels, frames):
    """Keep the same corrections. Gate extra reports from a Home pause like nearby ones."""
    width = len(channels) - (channels[-1] == 140)
    rules = Reference(True), Reference(True), Reference(True)
    stream = proposals_with_home(channels, frames, pause_home=True)
    return [step(rules, f.samples[:width], *proposal)
            for f, proposal in zip(frames, stream, strict=True)]


def returns(t, center):
    for cells in (*combinations(CELLS, 3), CELLS):
        yield cells, rebound(t, center, cells, model=replay)


def release(t, length):
    """Return the same cells to zero for the first scans after the tap."""
    frames = pulse(t, t.lift - 1, 1)
    end = t.tap[1]
    for i in range(end, end + length):
        frames[i] = inject(t.start, frames[i], dict.fromkeys(CELLS, 0))
    rows = replay(t.start.channels, frames)
    return tuple(map(sum, zip(*rows[end:], strict=True)))


def quiet(t):
    """Try one four-cell return at each quiet scan after the follow-up window."""
    frames = pulse(t, t.lift - 1, 1)
    begin, end = t.tap
    rules = Reference(True), Reference(True), Reference(True)
    distant = Distant(t.start.channels, frames[0].scan - 1, pause_home=True)
    stream = proposals_with_home(t.start.channels, frames, pause_home=True)
    for i, (f, proposal) in enumerate(zip(frames, stream, strict=True)):
        if distant.state and f.scan > distant.state + 1 and not begin <= i < end:
            shifts = {c: v for c, v in enumerate(distant.shift) if v}
            raw = dict(enumerate(f.samples[:140])) | dict.fromkeys(CELLS, 0)
            if (not proposal[2] or tuple(shifts) != CELLS or max(shifts.values()) < THRESHOLD
                    or max(raw.values()) >= THRESHOLD):
                raise ValueError("expected a corrected distant peak after Home")
            copies = tuple(replace(rule) for rule in rules)
            yield f.scan, step(copies, tuple(raw.values()), False, (raw, shifts, False), True)
        step(rules, f.samples[:140], *proposal)
        distant.step(f.scan, f.samples)


def main():
    print("Starts, overlaps, overlap scans, Home, simultaneous", history(model=replay))
    results = {}
    for args in grid_recordings():
        t = Trial(*args)
        if (t.exp, t.number) in CASES:
            windows = list(quiet(t))
            print(t.exp, t.number, "quiet scans", len(windows),
                  "accepted", tuple(map(sum, zip(*(row for _, row in windows), strict=True))),
                  "remaining", [scan for scan, row in windows if any(row[1:])])
            for center in (False, True):
                for cells, (scan, early, counts) in returns(t, center):
                    print(t.exp, t.number, "center", center, cells, scan, early, counts)
            for length in (1, 3):
                print(t.exp, t.number, "after lift", length, release(t, length))
        for label, counts in trials(t, model=replay, score=tap_counts):
            results.setdefault(label, []).append(counts)
    print("Pause, every scan, onset only (taps, scans)")
    for label, rows in results.items():
        print(label, totals(rows))


if __name__ == "__main__":
    main()
