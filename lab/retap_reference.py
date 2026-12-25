"""Experiment 103. Retain a clear reference for one scan after a rejected onset."""

from collections.abc import Callable
from dataclasses import dataclass, replace

from lab.coordinates import THRESHOLD
from lab.guarded_retaps import controls, grid_recordings, pulse_trials
from lab.retap_continuation import cases
from lab.retap_home import Trial
from lab.retap_neighbor_rise import center_case, qualifies
from lab.retap_release import disturb, injections, margin
from lab.retap_rise_only import nearby_sweep, proposals, score
from lab.retap_rises import checks, evidence, perturbed_trials, totals


@dataclass
class Reference:
    retain: bool
    anchor: tuple[int, ...] | None = None
    active: bool = False
    pending: bool = False
    retain_partial: bool = False
    distant_limit: int | None = None
    partial_limit: int | None = None
    partial_growth: int | None = None
    required_peak: int | None = None
    partial_neighbors: tuple[int, int] | None = None
    partial_samples: tuple[int, ...] | None = None
    neighbor_check: Callable = qualifies

    def step(self, samples, screen, extra, *, require_neighbor=False):
        """Only one rejected onset can defer replacing the clear reference."""
        keep = False
        # A partial rise gets exactly one chance, including a quiet next scan.
        required, self.required_peak = self.required_peak, None
        previous, self.partial_samples = self.partial_samples, None
        if extra is not None and self.anchor is not None:
            raw, shifts, local = extra
            two, three, _ = checks(*evidence(raw, shifts, self.anchor))
            screen = three
            limit = 24 if local or require_neighbor else self.distant_limit
            if screen and limit is not None and not self.neighbor_check(limit, raw, shifts, self.anchor):
                screen = False
            if screen and required is not None:
                screen = corrected_peak(raw, shifts) >= required
            if screen and previous is not None and self.partial_neighbors is not None:
                # Guard still uses the last clear scan. Only the new neighbor
                # check measures movement since the provisional scan.
                count, minimum = self.partial_neighbors
                _, near = evidence(raw, shifts, previous)
                screen = sum(rise >= minimum for rise in near) >= count
            if not screen and self.retain and not self.active and not self.pending:
                # A full rise retains Guard's original one-scan grace period.
                keep = three
                if not three and self.retain_partial and two:
                    keep = self.partial_limit is None or qualifies(self.partial_limit, raw, shifts, self.anchor)
                    if keep and self.partial_neighbors is not None:
                        self.partial_samples = samples
                    if keep and self.partial_growth is not None:
                        self.required_peak = corrected_peak(raw, shifts) + self.partial_growth
        if not screen and not keep:
            self.anchor = samples
        self.active = screen
        self.pending = keep
        return screen


def corrected_peak(raw, shifts):
    return max(value + shifts.get(c, 0) for c, value in raw.items())


def replay(channels, frames):
    width = len(channels) - (channels[-1] == 140)
    rules = Reference(False), Reference(True)
    return [tuple(rule.step(f.samples[:width], screen, extra) for rule in rules)
            for f, (screen, extra) in zip(frames, proposals(channels, frames), strict=True)]


def before_tap(t, *, shorten=False):
    frames, shifts, _ = center_case(t)
    begin, end = t.tap
    if shorten:
        # Keep only the original first tap scan. Simulate immediate release.
        end = begin + 1
        release = replace(frames[end], samples=frames[begin - 1].samples)
        frames = frames[:end] + [release]
    for length, gap in ((1, 1), (1, 0), (2, 0), (3, 0)):
        i = begin - gap - length
        rows = disturb(t.start.channels, frames, i, dict.fromkeys(shifts, 0), length, model=replay)
        if any(any(row) for row in rows[end:]):
            raise ValueError("activity after release")
        early = tuple(map(sum, zip(*rows[i:begin], strict=True)))
        tap = tuple(map(sum, zip(*rows[begin:end], strict=True)))
        yield length, gap, early, tap


def quiet_runs(t):
    """Test one to three consecutive returns to zero, each with its own history."""
    frames, shifts, first = center_case(t)
    begin, end = t.tap
    rules = Reference(False), Reference(True)
    for i, (screen, extra) in enumerate(proposals(t.start.channels, frames)):
        if i >= first and not begin <= i < end:
            # Both corrections are final. Only the nearby proposal is possible.
            copies = tuple(replace(rule) for rule in rules)
            counts = [0, 0]
            for length in (1, 2, 3):
                j = i + length - 1
                if j >= len(frames) or j == begin:
                    break
                raw = dict(enumerate(frames[j].samples[:140])) | dict.fromkeys(shifts, 0)
                if max(raw.values()) >= THRESHOLD:
                    raise ValueError("expected no ordinary contact")
                samples = tuple(raw.values())
                for k, rule in enumerate(copies):
                    counts[k] += rule.step(samples, False, (raw, shifts, True))
                yield frames[i].scan, length, tuple(counts)
        for rule in rules:
            down = rule.step(frames[i].samples[:140], screen, extra)
            if down and i >= first and not begin <= i < end:
                raise ValueError("expected quiet interval")


def main():
    print("Previous reference, retain for one scan")
    trials = [Trial(*args) for args in grid_recordings()]
    quiet = []
    for t in trials:
        if (t.exp, t.number) in ((90, 6), (94, 3), (96, 6)):
            print(t.exp, "length, gap, early reports, tap scans", *before_tap(t))
            print(t.exp, "shortened", *before_tap(t, shorten=True))
            quiet.extend(quiet_runs(t))
    for length in (1, 2, 3):
        windows = [(scan, counts) for scan, n, counts in quiet if n == length]
        print("Quiet runs", length, len(windows), "active", [r for r in windows if any(r[1])])

    print("Lite (taps, scans)", totals(score(t.start.channels, t.frames, t.tap, model=replay) for t in trials))
    for length in (1, 3):
        nearby = [row for t in trials for row in nearby_sweep(t, length, model=replay).values()]
        print("Nearby", length, totals(nearby))
    print("Marked with pulse", totals(score(*p, model=replay) for p in pulse_trials()))
    print("Earlier controls", [score(*p, model=replay) for p in controls()])
    originals = list(cases())
    for name, start, frames, _ in originals:
        if any(a != b for a, b in replay(start.channels, frames)):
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
