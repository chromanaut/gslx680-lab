"""Experiment 65. Retry a missed neighbor only after a confirmed retap ends."""

from dataclasses import replace

from lab.coordinates import NOISE, THRESHOLD
from lab.lift_replay import (Candidate, OVERLAPS, Projection, RETAPS, adjacent,
                             compare, project, trials)


class Retry:
    """Keep the ordinary rule independent of any provisional screen shift."""

    def __init__(self, channels, baseline, support):
        self.rule = Candidate(channels, baseline)
        self.support = support
        self.pending = {}
        self.confirmed = {}
        self.quiet = 0
        self.confirmed_at = None

    def step(self, scan, samples):
        rule = self.rule
        values = [d + s for d, s in zip(samples, rule.shift, strict=True)]
        for i, (amount, neighbors) in self.confirmed.items():
            if self.support is None or any(values[j] >= self.support for j in neighbors):
                values[i] += amount
        peak = rule.step(scan, samples)
        if scan == rule.state and scan <= rule.last_scan:
            expanded = rule.expand(rule.shift, 96)
            for i, amount in enumerate(expanded):
                if amount and not rule.shift[i]:
                    neighbors = [j for j, s in enumerate(rule.shift[:20]) if s and adjacent(i, j)]
                    self.pending[i] = (amount, neighbors)
        elif self.pending:
            self.retry(scan, samples, values, peak)
        return max(0, *values[:20]), len(values) == 21 and values[20] >= THRESHOLD

    def retry(self, scan, samples, values, peak):
        rule = self.rule
        if scan > rule.last_scan:
            self.pending.clear()
        elif scan == rule.state + 1:
            # A quiet follow-up already had its normal, strict opportunity.
            self.pending = {i: (amount, neighbors) for i, (amount, neighbors) in self.pending.items()
                            if any(values[j] >= THRESHOLD for j in neighbors)}
        elif peak >= THRESHOLD:
            if self.quiet:  # another contact interrupted the release
                self.pending.clear()
        else:
            self.quiet += 1
            # The ordinary join has finished. Overwrite all five slots before scoring.
            rule.history.append(samples)
            # As on the first lift, allow five scans and one follow-up.
            if self.quiet >= rule.history.maxlen:
                changes = list(rule.changes())
                for i, (amount, neighbors) in self.pending.items():
                    if changes[i] and abs(changes[i] - amount) <= NOISE:
                        self.confirmed[i] = (min(amount, changes[i]), neighbors)
                if self.confirmed:
                    self.confirmed_at = scan
                if self.confirmed or self.quiet > rule.history.maxlen:
                    self.pending.clear()


def replay(frames, support):
    retry = Retry(len(frames[0].samples), frames[0].scan - 1, support)
    peaks, home = zip(*(retry.step(f.scan, f.samples) for f in frames))
    shifts = retry.rule.shift.copy()
    for i, (amount, _) in retry.confirmed.items():
        shifts[i] = amount
    return Projection(retry.rule.state, tuple(shifts), peaks, home)


def rebound(frames):
    """Replace only 67 with zero between trial four's confirmation and next hold."""
    first = next(i for i, f in enumerate(frames) if f.scan == 140)
    stop = len(frames) - 16
    if not first < stop or any(f.down or f.bezel >= THRESHOLD for f in frames[first:stop]):
        raise ValueError("expected a quiet interval after confirmation")
    changed = list(frames)
    for i in range(first, stop):
        samples = frames[i].samples
        changed[i] = replace(frames[i], samples=samples[:7] + (0,) + samples[8:])
    return changed, slice(first, stop)


def main():
    retaps, overlaps = list(trials(RETAPS)), list(trials(OVERLAPS))
    control = {name: project(f) for name, f, _ in retaps + overlaps}
    fourth = next(f for name, f, _ in retaps if name == "second-retaps-a4 4")
    changed, quiet = rebound(fourth)
    compare(retaps, overlaps, control, "original", control)
    for support in (None, 0, 32, NOISE, THRESHOLD):
        results = {name: replay(f, support) for name, f, _ in retaps + overlaps}
        compare(retaps, overlaps, control, f"retry support {support}", results)
        false = replay(changed, support).screen[quiet]
        print(f"  Simulated rebound: {sum(false)}/{len(false)} false screen scans")


if __name__ == "__main__":
    main()
