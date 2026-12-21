"""Replay short retaps using only the original recorded signals for decisions."""

from itertools import islice

from lab.baseline import starts
from lab.coordinates import NOISE, THRESHOLD
from lab.lift_replay import OVERLAPS, RETAPS, intervals, project_with, score
from lab.peaks import NEIGHBORS
from lab.recovery import Recovery


WIDE = ("neighborhood-touch-a4", "neighborhood-touch-a4-higher", "follow-touch-a4")
MISS = "neighborhood-touch-a4 4"
SPLIT = "second-retaps-a4 4"


class Settling(Recovery):
    """Allow one partially settled sample before a stable four-scan drop."""

    def __init__(self, channels, baseline, allowance):
        self.channels = channels
        self.allowance = allowance
        super().__init__(len(channels), stable=5, window=1024, join=True, baseline=baseline,
                         bezel=len(channels) - 1 if channels[-1] == 140 else None)

    def changes(self):
        strict = list(super().changes())
        # Preserve the original decision, follow-up and independent Home rule.
        if self.state or sum(map(bool, strict)) >= 2 or (self.bezel is not None and strict[self.bezel]):
            return strict
        tail = self.stable_changes(NOISE, history=islice(self.history, 1, None))
        proposals = strict.copy()
        for i, amount in enumerate(tail):
            if not amount or strict[i] or i == self.bezel:
                continue
            first = self.history[0][i]
            # First reading must be a shallower drop than the four stable
            # ones. Limit how positive it would be under the proposed shift.
            if -amount - NOISE < first <= -(THRESHOLD - NOISE) and first + amount <= self.allowance:
                proposals[i] = amount
        active = {c for c, a in zip(self.channels, proposals, strict=True) if a}
        if not 2 <= len(active) <= 12:
            return strict
        # Require a physical neighbor, accounting for interleaved columns.
        return [a if a and any(j in active for j in NEIGHBORS[c]) else 0
                for c, a in zip(self.channels, proposals, strict=True)]


def replay(start, frames, stable=5, *, allowance=None):
    baseline = frames[0].scan - 1
    rule = model(start.channels, baseline, stable, allowance)
    return project_with(frames, rule, start.width)


def model(channels, baseline, stable=5, allowance=None):
    if allowance is not None:
        return Settling(channels, baseline, allowance)
    return Recovery(len(channels), stable=stable, baseline=baseline, window=1024, join=True,
                    bezel=len(channels) - 1 if channels[-1] == 140 else None)


def rebound(start, frames, begin, **options):
    """Keep the measured prefix. Return only channel 52 to zero instead of tapping."""
    rule = model(start.channels, frames[0].scan - 1, **options)
    for f in frames[:begin]:
        rule.step(f.scan, f.samples)
    quiet = list(frames[begin - 1].samples)
    quiet[start.channels.index(52)] = 0
    return rule.step(frames[begin].scan, quiet)


def wide_tap(frames):
    """Stop before the separately cued gentle hold."""
    lift = next(i for i, f in enumerate(frames) if not f.down)
    tap = next(i for i in range(lift, len(frames)) if frames[i].down)
    end = next(i for i in range(tap, len(frames)) if not frames[i].down)
    if end + 24 > len(frames) or any(f.down for f in frames[end:end + 24]):
        raise ValueError("missing release after retap")
    return tap, end


def recordings():
    for name in RETAPS + WIDE + OVERLAPS:
        data = list(starts(name))
        # Adaptive captures take a fresh untouched startup before each reset.
        trials = data[1::2] if name == "follow-touch-a4" else data[1:]
        for n, (start, frames) in enumerate(trials, 1):
            tap = None
            if name in RETAPS:
                tap, _ = intervals(frames, n == len(trials))
            elif name in WIDE:
                tap = wide_tap(frames)
            yield f"{name} {n}", start, frames, tap


def compare(cases, control, **options):
    taps, gained, lost, home = {}, {}, {}, []
    for name, start, frames, tap in cases:
        old = control[name]
        result = replay(start, frames, **options) if options else old
        if tap:
            taps[name] = score(result, tap, tap[1] + 24)[0]
        if result.home != old.home:
            home.append(name)
        for f, before, after in zip(frames, old.screen, result.screen, strict=True):
            if before != after:
                (gained if after else lost).setdefault(name, []).append((f.scan, f.down))
        if name == MISS or name.startswith("follow-touch-a4 "):
            begin, end = tap
            print(f"  {name}: decision {result.state}, tap peaks {result.peaks[begin:end]}")
        if name == MISS:
            print("  Simulated rebound peak:", rebound(start, frames, tap[0], **options))
        if name == SPLIT:
            print(f"  Following hold: {sum(result.screen[-16:])}/16 scans")
    print(f"  Clean retaps {sum(taps.values())}/{len(taps)}, changed Home trials {home}")
    print("  Failed projections:", [key for key, ok in taps.items() if not ok])
    for label, diff in (("Gained", gained), ("Lost", lost)):
        print(f"  {label} screen scans:", {k: [scan for scan, _ in v] for k, v in diff.items()})
    print("  Gains outside reference:", sum(not down for v in gained.values() for _, down in v))


def main():
    cases = list(recordings())
    control = {name: replay(start, fs) for name, start, fs, _ in cases}
    print(f"{len(cases)} starts, {sum(len(fs) for _, _, fs, _ in cases)} recorded scans")
    for name, start, frames, tap in cases:
        if name == MISS:
            print("Five clear scans before return:")
            rows = [f.samples for f in frames[tap[0] - 5:tap[0]]]
            for c, values in zip(start.channels, zip(*rows), strict=True):
                if min(values) <= -THRESHOLD:
                    print(f"  Channel {c}: {values}")
    for label, options in (("Five", {}), ("Four", {"stable": 4}),
                           ("Settling +0", {"allowance": 0}), ("Settling +64", {"allowance": NOISE})):
        print(label)
        compare(cases, control, **options)


if __name__ == "__main__":
    main()
