"""Experiment 117. Require independent support before retaining a partial rise."""

from lab.below_threshold import ramps
from lab.combined_recovery import compare
from lab.coordinates import NOISE
from lab.grid_onsets import trials
from lab.no_retap import prepare, recordings
from lab.partial_rise import step
from lab.paths import EXAMPLES
from lab.retap_confirm import inject
from lab.retap_reference import Reference
from lab.retap_rise_only import proposals_with_home


RULES = ("Five", "Guard", "Partial", "Witness24", "Witness64")


def replay(start, frames, *, growth_limits=(), neighbor_limits=()):
    """Vary only the retry after two neighbors rise but the third falls short."""
    rules = [Reference(True, distant_limit=24)]
    rules.extend(Reference(True, retain_partial=True, distant_limit=24, partial_limit=limit)
                 for limit in (None, 24, NOISE))
    rules.extend(Reference(True, retain_partial=True, distant_limit=24, partial_limit=24,
                           partial_growth=growth) for growth in growth_limits)
    rules.extend(Reference(True, retain_partial=True, distant_limit=24, partial_limit=24,
                           partial_neighbors=limits) for limits in neighbor_limits)
    rows = []
    stream = proposals_with_home(start.channels, frames, pause_home=True)
    for f, proposal in zip(frames, stream, strict=True):
        row = step(rules, f.samples[:start.width], *proposal)
        if proposal[0] and not all(row):
            raise ValueError("lost ordinary report")
        rows.append((proposal[0], *row))
    return tuple(zip(*rows, strict=True))


def marked(*, model=replay):
    return trials(EXAMPLES / "grid-onsets-a4.log.gz", model=lambda start, frames, _: model(start, frames))


def quiet_lifts():
    """Prepare the same Lite lift once for a sweep of independent windows."""
    trial = next(t for t in recordings() if (t.exp, t.number) == (94, 5))
    return tuple(prepare(trial, home) for home in (False, True))


def delayed_neighbor(*, model=replay, growth=0, additional=(), lifts=None):
    """Cross immediately on a quiet lift, then strengthen the third neighbor."""
    if lifts is None:
        lifts = quiet_lifts()
    for control in lifts:
        trial = control.trial
        if set(control.shifts) != {62, 67, 72, 77}:
            raise ValueError("expected four corrected electrodes")
        a = control.first
        level = 202 - control.shifts[67]
        # In the second case, replace one corrected rise with the measured
        # 82-count rise on an uncorrected neighbor in experiment 116.
        for cells, third in (((62, 67, 72), 57), ((62, 67), 52)):
            frames = control.frames.copy()
            for i in range(a, a + 4):
                values = dict.fromkeys(cells, level)
                if i > a:
                    values[67] += growth
                    for c, increase in additional:
                        values[c] = frames[i].samples[c] + increase
                if third == 52:
                    values[57] = frames[i].samples[57] + 82
                values[third] = frames[i].samples[third] + (24 if i == a else NOISE)
                frames[i] = inject(trial.start, frames[i], values)
            columns = model(trial.start, frames)
            if any(any(s[trial.lift:a]) or any(s[a + 4:]) for s in columns):
                raise ValueError("report outside the simulated interval")
            yield control.home, cells, tuple(sum(s[a:a + 4]) for s in columns)


def compare_history(model, names):
    # Count changed decisions even outside the scored tap intervals.
    gains = dict.fromkeys(names[2:], 0)
    losses = gains.copy()

    def audit(start, frames):
        columns = model(start, frames)
        for name, column in zip(gains, columns[2:], strict=True):
            for guard, active in zip(columns[1], column, strict=True):
                if guard != active:
                    (gains if active else losses)[name] += 1
        return columns

    print("Marked A4, reference length then active, early, late", *names)
    for n, row in enumerate(marked(model=audit), 1):
        print(n, len(row.levels), *((s.scans, s.early, s.late) for s in row.scores))
    compare(audit, names)
    print("Home, neighbors, first and later changes, false scans", *names)
    for home, count, initial, later, counts in ramps(model=audit):
        print(home, count, initial, later, *counts)
    print("Gained and lost scans against Guard across 114–116", gains, losses)


def main():
    compare_history(replay, RULES)
    print("Delayed neighbor, Home, corrected cells, false scans", *RULES)
    for home, cells, counts in delayed_neighbor():
        print(home, cells, *counts)


if __name__ == "__main__":
    main()
