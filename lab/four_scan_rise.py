"""Experiment 110. Check rises immediately after four stable scans."""

from dataclasses import replace
from statistics import median

from lab.coordinates import NOISE, THRESHOLD
from lab.four_scan import controls, proposal, replace_tap
from lab.guarded_retaps import grid_recordings
from lab.lift_replay import score
from lab.partial_rise import CASES, GROUPS, paired
from lab.pause_recovery import held
from lab.peaks import NEIGHBORS
from lab.retap_confirm import inject
from lab.retap_continuation import cases
from lab.retap_home import Trial
from lab.retap_rises import checks, peak_rises
from lab.short_gap import replay as control


def witness(raw, shifts, anchor):
    """Return the strongest rising, uncorrected neighbor relative to background."""
    peak, delta = peak_rises(raw, shifts, anchor)
    near = [c for c in NEIGHBORS[peak] if c in raw]
    rises = sorted((delta[c] for c in near), reverse=True)
    if not checks(delta[peak], rises)[1]:
        return None
    levels = [raw[c] for c in near if not shifts[c] and delta[c] >= 24]
    if not levels:
        return None
    return max(levels) - median(v for c, v in raw.items() if not shifts[c])


def replay(start, frames):
    """Compare ordinary recovery, rises alone and rises with a level check."""
    ordinary = control(start, frames)
    decision = proposal(start, frames)
    if decision is None:
        return ordinary, ordinary, ordinary

    i, amounts = decision
    channels = start.channels[:start.width]
    shifts = dict(zip(channels, amounts, strict=True))
    anchor = frames[i].samples[:start.width]
    rise = list(ordinary.peaks)
    level = rise.copy()
    minimum = THRESHOLD - NOISE
    deadline = frames[0].scan - 1 + 1024
    for j in range(i + 1, len(frames)):
        f = frames[j]
        # A missed opportunity or an ordinary contact retires the proposal.
        if f.scan != frames[j - 1].scan + 1 or f.scan > deadline or rise[j] >= THRESHOLD:
            break
        raw = dict(zip(channels, f.samples[:start.width], strict=True))
        peak = max(raw[c] + shifts[c] for c in channels)
        if peak < THRESHOLD:
            break
        support = witness(raw, shifts, anchor)
        if support is None:
            break
        rise[j] = peak
        if minimum is not None and support >= minimum:
            level[j] = peak
            minimum = NOISE
        else:
            minimum = None
    return ordinary, replace(ordinary, peaks=tuple(rise)), replace(ordinary, peaks=tuple(level))


def paired_trials():
    """Run the paired disturbances with and without a Home pulse."""
    for args in grid_recordings():
        if args[:2] not in CASES:
            continue
        t = Trial(*args)

        def model(channels, frames):
            rows = replay(t.start, frames)
            if rows[0] != rows[1] or rows[0] != rows[2]:
                raise ValueError("changed paired replay")
            return list(zip(*(r.screen for r in rows), strict=True))

        for home in (False, True):
            for cells in GROUPS:
                for length in (1, 2, 3):
                    early, counts, late = paired(t, cells, length, home=home, model=model)
                    yield home, early[0], counts[0], len(late)


def main():
    trials = list(cases())
    results = [(name, fs, tap, replay(s, fs)) for name, s, fs, tap in trials]
    print(len(trials), "starts,", sum(len(fs) for _, _, fs, _ in trials), "scans")
    for k, rule in enumerate(("Five", "Rise", "Level")):
        clean = [score(rows[k], tap, tap[1] + 24)[0] for _, _, tap, rows in results if tap]
        added = [(name, f.scan) for name, fs, _, rows in results
                 for f, old, new in zip(fs, rows[0].screen, rows[k].screen, strict=True)
                 if new and not old]
        print(rule, sum(clean), "clean of", len(clean), "added", added)

    grid = [(replay(s, fs), tap) for _, _, s, fs, _, _, tap in grid_recordings()]
    lifts = [replay(s, fs) for log in ("lift-control-a4", "lift-control-repeat-a4")
             for s, fs in held(log)]
    print("Lite tap scans", [sum(sum(rows[k].screen[slice(*tap)]) for rows, tap in grid)
                            for k in range(3)])
    for name, group in (("Lite", [rows for rows, _ in grid]), ("Lift", lifts)):
        print(name, len(group), "starts, changed", sum(len(set(rows)) > 1 for rows in group))
    runs = list(paired_trials())
    for home in (False, True):
        group = [row for flag, *row in runs if flag == home]
        print("Paired, Home", home, len(group), "unchanged. Early, tap, late scans",
              *(sum(column) for column in zip(*group, strict=True)))

    for name, s, fs, tap in trials:
        if name in ("centered 4", "centered 8"):
            i, amounts = proposal(s, fs)
            channels = s.channels[:s.width]
            shifts = dict(zip(channels, amounts, strict=True))
            anchor = fs[i].samples[:s.width]
            print(name, "neighbor levels",
                  *(witness(dict(zip(channels, f.samples[:s.width], strict=True)), shifts, anchor)
                    for f in fs[slice(*tap)]))

    print("Active scans: Five Rise Level")
    _, start, frames, (begin, end) = next(t for t in trials if t[0] == "centered 8")
    trial = frames.copy()
    original = frames[begin].samples[start.channels.index(52)]
    trial[begin] = inject(start, frames[begin], {52: original + 5})
    print("Centered 8, +5", *(sum(r.screen[begin:end]) for r in replay(start, trial)))
    for extra in (194, 195):
        trial, span = replace_tap(start, frames, -128, extra, 4)
        print("Immediate -128, +" + str(extra), *(sum(r.screen[span]) for r in replay(start, trial)))
    for label, start, trial, span in controls(trials):
        print(label, *(sum(r.screen[span]) for r in replay(start, trial)))


if __name__ == "__main__":
    main()
