"""Experiment 108. Require an uncorrected neighbor for distant reports without Home."""

from functools import partial
from itertools import combinations

from lab.guarded_retaps import controls, grid_recordings, grid_trials, pulse_trials
from lab.home_neighbor import CASES
from lab.home_pause import history, pulse
from lab.no_retap import prepare, recordings
from lab.partial_rise import GROUPS, paired, step
from lab.pause_recovery import held, project
from lab.retap_home import Trial
from lab.retap_reference import Reference
from lab.retap_rise_only import proposals_with_home, tap_counts
from lab.retap_rises import totals
from lab.short_gap import wide_tap


LIMITS = (None, 24, 15)


def replay(channels, frames, *, limits=LIMITS):
    """One pair per limit, every-scan first and partial-rise second."""
    width = len(channels) - (channels[-1] == 140)
    rules = tuple(Reference(True, retain_partial=retain, distant_limit=limit)
                  for limit in limits for retain in (False, True))
    stream = proposals_with_home(channels, frames, pause_home=True)
    return [step(rules, f.samples[:width], *proposal)
            for f, proposal in zip(frames, stream, strict=True)]


def no_retaps(limit):
    """Repeat the no-Home half of experiment 107, including full replay checks."""
    model = partial(replay, limits=(limit,))
    for t in recordings():
        control = prepare(t, False)
        if any(any(row) for row in model(t.start.channels, t.frames)[t.lift:]):
            raise ValueError("unmodified activity after lift")
        for size in range(1, len(control.shifts) + 1):
            for cells in combinations(control.shifts, size):
                rows = list(control.windows(cells, distant_limit=limit))
                if size == len(control.shifts):
                    control.check(next(w for w in rows if w.length == 3), model=model)
                    control.check(next(w for w in reversed(rows) if w.length == 3), model=model)
                yield t.exp, t.number, cells, len(rows), totals(w.reports for w in rows)


def sweep():
    for limit in LIMITS:
        count = 0
        for exp, n, cells, size, active in no_retaps(limit):
            count += size
            if any(windows for windows, _ in active):
                print("False reports", limit, exp, n, cells, active)
        print("No-retap windows", limit, count)


def paired_trials(home):
    """Separate taps already handled by ordinary recovery from extra reports."""
    for args in grid_recordings():
        if args[:2] not in CASES:
            continue
        t = Trial(*args)
        frames = pulse(t, t.lift - 1, 1) if home else t.frames
        ordinary = any(project(frames, t.start.width, pause=False).shifts)
        for cells in GROUPS:
            for length in (1, 2, 3):
                early, counts, late = paired(t, cells, length, home=home, model=replay)
                delayed = tuple(sum(row[i] for _, row in late) for i in range(len(counts)))
                yield ordinary, t.exp, cells, length, early, counts, delayed


def paired_summary(home):
    rows = list(paired_trials(home))
    for ordinary in (False, True):
        group = [row for row in rows if row[0] == ordinary]
        if group:
            print("Home", home, "ordinary correction", ordinary, len(group), "paired trials")
            for i, label in enumerate(("Early", "Tap", "Late"), 4):
                print(label, totals(row[i] for row in group))
            clean = [tuple(n if not (a or b) else 0 for a, n, b in zip(early, tap, late, strict=True))
                     for _, _, _, _, early, tap, late in group]
            print("Tap without early or late activity", totals(clean))
        for _, exp, cells, length, early, counts, delayed in group:
            if counts[:2] != counts[2:4] or counts[:2] != counts[4:]:
                print("Changed tap", exp, cells, length, early, counts, delayed)


def taps(trials):
    """Compare activity inside each reference tap and reject changes outside it."""
    for channels, frames, tap in trials:
        rows = replay(channels, frames)
        begin, end = tap
        if any(len(set(row)) != 1 for row in rows[:begin] + rows[end:]):
            raise ValueError("changed activity outside the retap")
        yield tap_counts(rows, tap)


def marked():
    for name in ("follow-touch-a4", "centered-retaps-a4"):
        for start, frames in held(name):
            yield start.channels, frames, wide_tap(frames)


def boundaries():
    """Check either side of the observed gap using the affected recordings."""
    limits = (14, 15, 16, 24)
    # Round five of follow-touch-a4 is the only changed marked retap.
    channels, frames, tap = list(pulse_trials())[4]
    counts = tap_counts(replay(channels, frames, limits=limits), tap)
    t = next(t for t in recordings() if (t.exp, t.number) == (94, 5))
    control = prepare(t, False)
    for i, limit in enumerate(limits):
        rows = control.windows(tuple(control.shifts), distant_limit=limit)
        yield limit, counts[2 * i:2 * i + 2], totals(w.reports for w in rows)


def main():
    print("Limits", LIMITS, "each with every-scan then partial-rise")
    print("Starts, overlaps, overlap scans, Home, simultaneous", history(model=replay))
    print("Lite", totals(taps((c, f, tap) for _, _, c, f, tap in grid_trials())))
    print("Marked", totals(taps(marked())))
    print("Marked with bottom pulse", totals(taps(pulse_trials())))
    print("Lift and bottom controls", totals(taps(controls())))
    for result in boundaries():
        print("Limit, marked tap scans, false windows and scans", result)
    for home in (False, True):
        paired_summary(home)
    sweep()


if __name__ == "__main__":
    main()
