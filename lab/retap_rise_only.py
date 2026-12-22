"""Experiment 101. Can simultaneous rises replace the raw neighbor cutoff?"""

from lab.coordinates import THRESHOLD
from lab.distant_recovery import Distant
from lab.guarded_retaps import ScreenPause, controls, grid_recordings, pulse_trials, support
from lab.pause_recovery import project
from lab.peaks import NEIGHBORS
from lab.retap_continuation import cases
from lab.retap_home import Trial
from lab.retap_release import disturb, injections, margin
from lab.recovery_rebounds import groups
from lab.retap_rises import checks, evidence, perturbed_trials, totals


def confirm(raw, shifts, anchors, neighbor_checks, *, local):
    """Score one extra report against each model's own last clear scan."""
    gated = local and not support(raw, shifts)[1]
    row = [False] * len(anchors)
    for j, previous in enumerate(anchors):
        if previous is None or (j == 0 and gated):
            continue
        row[j] = checks(*evidence(raw, shifts, previous))[1]
        if local and row[j] and j >= 2:
            row[j] = neighbor_checks[j - 2](raw, shifts, previous)
    return tuple(row)


def proposals(channels, frames, *, pause_home=False):
    """Yield ordinary screen activity and any extra candidate before updating shifts."""
    for screen, extra, _ in proposals_with_home(channels, frames, pause_home=pause_home):
        yield screen, extra


def proposals_with_home(channels, frames, *, pause_home):
    """Also identify distant corrections that followed a Home-only pause."""
    for screen, far, near, paused in proposal_paths(channels, frames, pause_home=pause_home):
        yield screen, far or near, paused


def proposal_paths(channels, frames, *, pause_home):
    """Expose each path before distant priority hides the nearby proposal."""
    paused = False
    width = len(channels) - (channels[-1] == 140)
    ordinary = project(frames, width, pause=False)
    distant = Distant(channels, frames[0].scan - 1, pause_home=pause_home)
    nearby = ScreenPause(channels, frames[0].scan - 1, pause_home=pause_home)
    for f, screen, home in zip(frames, ordinary.screen, ordinary.home, strict=True):
        choices = []
        for rule in (distant, nearby):
            if width < len(channels) and (f.samples[-1] + rule.shift[-1] >= THRESHOLD) != home:
                raise ValueError("changed Home report")
            extra = None
            if not screen and any(v and f.samples[i] + v >= THRESHOLD
                                  for i, v in enumerate(rule.shift[:width])):
                raw = dict(zip(channels[:width], f.samples[:width], strict=True))
                shifts = dict(zip(channels, rule.shift, strict=True))
                local = rule is nearby and bool(rule.blocked)
                extra = raw, shifts, local
            choices.append(extra)
        yield screen, *choices, paused
        if (pause_home and not distant.state and f.scan <= distant.last_scan
                and home and max(f.samples[:width]) < THRESHOLD):
            paused = True
        for rule in (distant, nearby):
            rule.step(f.scan, f.samples)


def replay(channels, frames, *, neighbor_checks=()):
    """Compare experiment 100 and rises alone, with separate last-clear scans."""
    width = len(channels) - (channels[-1] == 140)
    anchors = [None] * (2 + len(neighbor_checks))
    rows = []
    for f, (screen, extra) in zip(frames, proposals(channels, frames), strict=True):
        row = (screen,) * len(anchors)
        if extra is not None:
            raw, shifts, local = extra
            row = confirm(raw, shifts, anchors, neighbor_checks, local=local)
        for j, active in enumerate(row):
            if not active:
                anchors[j] = f.samples[:width]
        rows.append(row)
    return rows


def score(channels, frames, tap, *, model=replay):
    return score_rows(model(channels, frames), tap)


def score_rows(rows, tap):
    begin, end = tap
    if any(len(set(row)) > 1 for row in rows[:begin] + rows[end:]):
        raise ValueError("changed activity outside retap")
    if any(row[0] and not row[1] for row in rows):
        raise ValueError("lost screen report")
    return tap_counts(rows, tap)


def tap_counts(rows, tap):
    """Count contiguous reports without assuming one model contains another."""
    begin, end = tap
    if begin == end:
        return (0,) * len(rows[0])
    counts = []
    for column in zip(*rows[begin:end], strict=True):
        active = [i for i, down in enumerate(column) if down]
        if active and active[-1] - active[0] + 1 != len(active):
            raise ValueError("split retap")
        counts.append(len(active))
    return tuple(counts)


def nearby_sweep(trial, length, *, model=replay):
    changed = {}
    for c in (trial.center,) + NEIGHBORS[trial.center]:
        frames = trial.raised(c, trial.lift - length, length, THRESHOLD)
        changed[c] = score(trial.start.channels, frames, trial.tap, model=model)
    return changed


def center_returns(trial, *, model=replay):
    """Rebound before and after a retap hidden by a one-scan center pulse."""
    frames = trial.raised(trial.center, trial.lift - 1, 1, THRESHOLD)
    channels = trial.start.channels
    begin, end = trial.tap
    base = model(channels, frames)
    if any(row[0] for row in base[begin:end]) or not any(row[1] for row in base[begin:end]):
        raise ValueError("expected a recovered retap")
    rule = ScreenPause(channels, frames[0].scan - 1)
    for f in frames[:begin]:
        rule.step(f.scan, f.samples)
    shift = {c: v for c, v in enumerate(rule.shift[:140]) if v}
    first = rule.state + 2 - frames[0].scan
    if not trial.lift <= first < begin:
        raise ValueError("expected final correction before the retap")
    for i in (first, end):
        if any(base[i]):
            raise ValueError("expected a clear reference scan")
        for size in range(1, 5):
            for group in groups(shift, size):
                rows = disturb(channels, frames, i, dict.fromkeys(group, 0), 1, model=model)
                if rows[:i] != base[:i] or rows[i + 1:] != base[i + 1:]:
                    raise ValueError("unexpected changes beyond injected scan")
                yield frames[i].scan, base[i - 1][1], group, rows[i]


def main():
    print("With raw cutoff, rises alone (retaps, scans)")
    trials = [Trial(*args) for args in grid_recordings()]
    plain = []
    for t in trials:
        rows = replay(t.start.channels, t.frames)
        if tuple(row[0] for row in rows) != t.screen:
            raise ValueError("baseline differs from experiment 100")
        plain.append(score(t.start.channels, t.frames, t.tap))
    print("Lite", totals(plain))
    for length in (1, 3):
        nearby = []
        for t in trials:
            results = nearby_sweep(t, length)
            nearby.extend(results.values())
            recovered = sorted(c for c, (a, b) in results.items() if not a and b)
            if recovered:
                print(t.exp, t.number, "recovered", recovered)
                if length == 1:
                    print("Center returns", [r for r in center_returns(t) if any(r[-1])])
        print("Nearby", length, totals(nearby))
    print("Marked with pulse", totals(score(*p) for p in pulse_trials()))
    print("Earlier controls", [score(*p) for p in controls()])
    originals = list(cases())
    for name, start, frames, _ in originals:
        if any(a != b for a, b in replay(start.channels, frames)):
            raise ValueError(f"changed original start {name}")
    print("Unchanged original starts", len(originals))
    for label, args in perturbed_trials():
        print(label, score(*args))
    returns = list(injections(model=replay))
    print("Early onsets", [row for row in returns if not row[2]])
    print("Extensions", [row for row in returns if row[2] and any(row[-1])])
    print("Fourth reading", *margin(model=replay))


if __name__ == "__main__":
    main()
