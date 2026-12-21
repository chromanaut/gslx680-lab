"""Experiment 79. Compare a neighbor's rise with the larger rise in a provisional pair."""

from dataclasses import replace

from lab.coordinates import NOISE
from lab.lift_rebound import rebound
from lab.retap_confirm import inject
from lab.retap_continuation import cases, compare, replay as project
from lab.short_gap import MISS, SPLIT, replay as control, wide_tap


# All variants retain the Sustained minimums and continuation checks.
# A pair still below background could be returning toward its held-start level.
CHECKS = {
    "Sustained": lambda large, extra, positive: True,
    "Quarter": lambda large, extra, positive: 4 * extra >= large,
    "Either": lambda large, extra, positive: positive or 4 * extra >= large,
    "Half": lambda large, extra, positive: positive or 2 * extra >= large,
}


def replay(start, frames, ordinary=None):
    return project(start, frames, ordinary, onsets=CHECKS)


def sweep(start, frames, peak, extra):
    """Vary a simultaneous return at each quiet scan, always with its original history."""
    _, quiet = rebound(frames)
    counts = dict.fromkeys(CHECKS, 0)
    ordinary = 0
    for i in range(quiet.start, quiet.stop):
        values = {67: peak, 77: -128}
        for c in (62, 72):
            values[c] = frames[i].samples[start.channels.index(c)] + extra
        trial = frames[:i] + [inject(start, frames[i], values)]
        base = control(start, trial)
        ordinary += base.screen[-1]
        for rule, result in replay(start, trial, base).items():
            counts[rule] += result.screen[-1]
    return ordinary, *counts.values()


def overshoot(start, frames, extra):
    """Replace the tap with a copy of the preceding clear scan and a partial rebound."""
    begin, _ = wide_tap(frames)
    quiet = replace(frames[begin - 1], scan=frames[begin].scan)
    values = {52: -128, 57: 96, 62: quiet.samples[start.channels.index(62)] + extra}
    return frames[:begin] + [inject(start, quiet, values)]


def main():
    trials = list(cases())
    compare(trials, CHECKS, replay)
    print("Simultaneous onsets: 67, added to 62 and 72, Five,", *CHECKS)
    _, start, frames, _ = next(t for t in trials if t[0] == SPLIT)
    for peak in (-128, -256):
        for extra in (NOISE, 96, 128, 160):
            print(peak, extra, *sweep(start, frames, peak, extra))

    print("Overshoot peaks: added to 62, Five,", *CHECKS)
    _, start, frames, _ = next(t for t in trials if t[0] == MISS)
    for extra in (0, NOISE // 2 - 1, NOISE // 2):
        trial = overshoot(start, frames, extra)
        ordinary = control(start, trial)
        reports = replay(start, trial, ordinary)
        print(extra, ordinary.peaks[-1], *(r.peaks[-1] for r in reports.values()))


if __name__ == "__main__":
    main()
