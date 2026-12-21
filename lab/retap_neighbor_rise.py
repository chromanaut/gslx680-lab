"""Experiment 102. Check the rise on a neighbor without a lift correction."""

from functools import partial

from lab.coordinates import THRESHOLD
from lab.distant_recovery import Distant
from lab.guarded_retaps import ScreenPause, controls, grid_recordings, pulse_trials
from lab.peaks import NEIGHBORS
from lab.retap_continuation import cases
from lab.retap_home import Trial
from lab.retap_release import disturb, injections, margin
from lab.retap_rise_only import center_returns, confirm, nearby_sweep, replay as compare, score
from lab.retap_rises import peak_rises, perturbed_trials, totals


LIMITS = (16, 24, 32, 64)


def independent_rise(raw, shifts, previous):
    """Only measured physical neighbors with zero correction can contribute."""
    peak, delta = peak_rises(raw, shifts, previous)
    return max((delta[c] for c in NEIGHBORS[peak] if c in raw and not shifts.get(c)), default=None)


def qualifies(limit, raw, shifts, previous):
    rise = independent_rise(raw, shifts, previous)
    return rise is not None and rise >= limit


RULES = tuple(partial(qualifies, limit) for limit in LIMITS)


def replay(channels, frames):
    return compare(channels, frames, neighbor_checks=RULES)


def center_case(t):
    """Get the fixed corrections for a missed center placement."""
    frames = t.raised(t.center, t.lift - 1, 1, THRESHOLD)
    channels = t.start.channels
    begin, _ = t.tap
    distant = Distant(channels, frames[0].scan - 1)
    nearby = ScreenPause(channels, frames[0].scan - 1)
    for f in frames:
        distant.step(f.scan, f.samples)
        nearby.step(f.scan, f.samples)
    shift = {c: v for c, v in enumerate(nearby.shift) if v}
    first = nearby.state + 2 - frames[0].scan
    if (any(distant.shift) or set(shift) != {52, 57, 62, 67} or not nearby.blocked
            or not t.lift <= first < begin):
        raise ValueError("expected four final nearby corrections only")
    return frames, shift, first


def quiet_returns(t):
    """Independently return all four corrected cells to zero on each quiet scan."""
    frames, shift, first = center_case(t)
    base = replay(t.start.channels, frames)
    begin, end = t.tap
    # The corrections are fixed after the follow-up. Score single injections
    # without feeding a simulated report into the next independent trial.
    anchors = [None] * len(base[0])
    for i, f in enumerate(frames):
        if i >= first and not begin <= i < end:
            raw = dict(enumerate(f.samples[:140])) | dict.fromkeys(shift, 0)
            if any(base[i]) or max(raw.values()) >= THRESHOLD:
                raise ValueError("expected quiet screen")
            row = confirm(raw, shift, anchors, RULES, local=True)
            yield f.scan, row
        for j, down in enumerate(base[i]):
            if not down:
                anchors[j] = f.samples[:140]


def before_tap(t):
    """Follow the next tap when a rebound is one or two scans early."""
    frames, shift, _ = center_case(t)
    begin, end = t.tap
    changes = dict.fromkeys(shift, 0)
    tap = dict(enumerate(frames[begin].samples[:140]))
    onset = independent_rise(tap, shift, frames[begin - 1].samples[:140])
    for i in (begin - 2, begin - 1):
        raw = dict(enumerate(frames[i].samples[:140])) | changes
        rise = independent_rise(raw, shift, frames[i - 1].samples[:140])
        rows = disturb(t.start.channels, frames, i, changes, 1, model=replay)
        counts = tuple(map(sum, zip(*rows[begin:end], strict=True)))
        yield frames[i].scan, onset, rise, rows[i], counts


def main():
    print("Raw cutoff, rises alone, independent rise at", *LIMITS)
    trials = [Trial(*args) for args in grid_recordings()]
    print("Lite (taps, scans)", totals(score(t.start.channels, t.frames, t.tap, model=replay) for t in trials))
    for length in (1, 3):
        nearby = []
        for t in trials:
            results = nearby_sweep(t, length, model=replay)
            nearby.extend(results.values())
            missed = [row for row in results.values() if not row[0] and row[1]]
            if missed:
                print(t.exp, t.number, "recovered", totals(missed))
        print("Nearby", length, totals(nearby))
    for t in trials:
        if (t.exp, t.number) in ((90, 6), (94, 3), (96, 6)):
            original = list(center_returns(t, model=replay))
            quiet = list(quiet_returns(t))
            print(t.exp, "original injections", len(original), [r for r in original if any(r[-1])])
            print(t.exp, "quiet", len(quiet), *map(sum, zip(*(row for _, row in quiet), strict=True)))
            print("Surviving scans", [scan for scan, row in quiet if any(row[2:])])
            for scan, onset, rise, row, counts in before_tap(t):
                print("Before tap", scan, "original rise", onset, "injected rise", rise, row, counts)
    print("Marked with pulse", totals(score(*p, model=replay) for p in pulse_trials()))
    print("Earlier controls", [score(*p, model=replay) for p in controls()])
    originals = list(cases())
    for name, start, frames, _ in originals:
        if any(len(set(row)) > 1 for row in replay(start.channels, frames)):
            raise ValueError(f"changed original start {name}")
    print("Unchanged original starts", len(originals))
    for label, trial in perturbed_trials():
        print(label, score(*trial, model=replay))
    returns = list(injections(model=replay))
    print("Early onsets", [row for row in returns if not row[2]])
    print("Extensions", [row for row in returns if row[2] and any(row[-1])])
    print("Fourth reading", *margin(model=replay))


if __name__ == "__main__":
    main()
