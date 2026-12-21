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


def replay(channels, frames):
    """Compare experiment 100 and rises alone, with separate last-clear scans."""
    width = len(channels) - (channels[-1] == 140)
    ordinary = project(frames, width, pause=False)
    distant = Distant(channels, frames[0].scan - 1)
    nearby = ScreenPause(channels, frames[0].scan - 1)
    anchors = [None, None]
    rows = []
    for f, screen, home in zip(frames, ordinary.screen, ordinary.home, strict=True):
        row = [screen, screen]
        for rule in (distant, nearby):
            if width < len(channels) and (f.samples[-1] + rule.shift[-1] >= THRESHOLD) != home:
                raise ValueError("changed Home report")
        if not screen:
            # A distant report still takes priority. Only the nearby path
            # can require an uncorrected neighbor above the noise cutoff.
            for rule in (distant, nearby):
                if not any(v and f.samples[i] + v >= THRESHOLD
                           for i, v in enumerate(rule.shift[:width])):
                    continue
                raw = dict(zip(channels[:width], f.samples[:width], strict=True))
                shifts = dict(zip(channels, rule.shift, strict=True))
                gated = rule is nearby and bool(rule.blocked) and not support(raw, shifts)[1]
                for j, previous in enumerate(anchors):
                    if previous is not None and not (j == 0 and gated):
                        row[j] = checks(*evidence(raw, shifts, previous))[1]
                break
        for j, active in enumerate(row):
            if not active:
                anchors[j] = f.samples[:width]
        rows.append(tuple(row))
        for rule in (distant, nearby):
            rule.step(f.scan, f.samples)
    return rows


def score(channels, frames, tap):
    begin, end = tap
    rows = replay(channels, frames)
    if any(a != b for a, b in rows[:begin] + rows[end:]):
        raise ValueError("changed activity outside retap")
    if any(a and not b for a, b in rows):
        raise ValueError("lost screen report")
    if begin == end:
        return 0, 0
    counts = []
    for column in zip(*rows[begin:end], strict=True):
        active = [i for i, down in enumerate(column) if down]
        if active and active[-1] - active[0] + 1 != len(active):
            raise ValueError("split retap")
        counts.append(len(active))
    return tuple(counts)


def nearby_sweep(trial, length):
    changed = {}
    for c in (trial.center,) + NEIGHBORS[trial.center]:
        frames = trial.raised(c, trial.lift - length, length, THRESHOLD)
        changed[c] = score(trial.start.channels, frames, trial.tap)
    return changed


def center_returns(trial):
    """Rebound before and after a retap hidden by a one-scan center pulse."""
    frames = trial.raised(trial.center, trial.lift - 1, 1, THRESHOLD)
    channels = trial.start.channels
    begin, end = trial.tap
    base = replay(channels, frames)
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
                rows = disturb(channels, frames, i, dict.fromkeys(group, 0), 1, model=replay)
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
