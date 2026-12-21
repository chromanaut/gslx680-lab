"""Experiment 100. Check Home and short screen contacts during held-start recovery."""

from dataclasses import dataclass, field

from lab.baseline import starts
from lab.coordinates import THRESHOLD
from lab.guarded_retaps import ScreenPause, grid_recordings
from lab.held import Frame, Start
from lab.lift_replay import OVERLAPS
from lab.pause_recovery import project
from lab.peaks import NEIGHBORS
from lab.retap_confirm import inject
from lab.retap_release import replay
from lab.retap_rises import checks, evidence, totals


def reports(start, frames):
    """Three at onset and continuation. The shared candidate check verifies Home."""
    ordinary = project(frames, start.width, pause=False)
    screen = tuple(row[2] for row in replay(start.channels, frames))
    if any(a and not b for a, b in zip(ordinary.screen, screen, strict=True)):
        raise ValueError("lost ordinary contact")
    return ordinary.screen, screen, ordinary.home


def overlaps():
    """Check the center rows and Home against the untouched reference after lift."""
    for name in OVERLAPS:
        for n, (start, frames) in enumerate(list(starts(name))[1:], 1):
            ordinary, screen, home = reports(start, frames)
            if screen != ordinary or home != tuple(f.home for f in frames):
                raise ValueError("changed center or Home reports")
            lift = next(i for i, f in enumerate(frames) if not f.down and f.bezel < THRESHOLD)
            missed = []
            for i, f in enumerate(frames):
                if home[i] != (i >= lift and f.bezel >= THRESHOLD):
                    raise ValueError("Home mismatch")
                if screen[i] != (i >= lift and f.down):
                    missed.append(f.scan)
            yield name, n, len(frames), sum(home), sum(a and b for a, b in zip(screen, home)), missed


@dataclass
class Trial:
    exp: int
    number: int
    start: Start
    frames: list[Frame]
    center: int
    lift: int
    tap: tuple[int, int]
    screen: tuple[bool, ...] = field(init=False, repr=False)

    def __post_init__(self):
        _, self.screen, home = reports(self.start, self.frames)
        if any(home) or self.start.channels != tuple(range(141)):
            raise ValueError("expected full grid with Home clear")

    def raised(self, channel, first, length, level):
        """Raise one electrode without erasing any stronger reading."""
        if length < 1 or first < 0 or first + length > len(self.frames):
            raise ValueError("pulse outside recording")
        frames = self.frames.copy()
        for i in range(first, first + length):
            f = frames[i]
            frames[i] = inject(self.start, f, {channel: max(f.samples[channel], level)})
        return frames

    def pulse(self, channel, length, *, overlap=False, level=THRESHOLD):
        begin, end = self.tap
        first = begin if overlap else self.lift - length
        frames = self.raised(channel, first, length, level)
        ordinary, screen, home = reports(self.start, frames)
        for i, down in enumerate(screen):
            pulse = level >= THRESHOLD and first <= i < first + length
            if home[i] != (channel == 140 and pulse):
                raise ValueError("unexpected Home report")
            if not begin <= i < end and down != (self.screen[i] or (channel != 140 and pulse)):
                raise ValueError(f"unexpected screen report {self.exp} {self.number} {channel} {i}")
        if (overlap or level < THRESHOLD) and screen != self.screen:
            raise ValueError("control changed screen reports")
        return sum(ordinary[begin:end]), sum(screen[begin:end])

    def nearby(self, length):
        return {c: self.pulse(c, length) for c in (self.center,) + NEIGHBORS[self.center]}

    def onset(self):
        """Separate the two checks after a pulse at the held center.

        Test each retap scan as a possible onset, even when the independent
        neighbor check would already have rejected that scan.
        """
        frames = self.raised(self.center, self.lift - 1, 1, THRESHOLD)
        begin, end = self.tap
        rule = ScreenPause(self.start.channels, frames[0].scan - 1)
        for i, f in enumerate(frames[:end]):
            if i >= begin:
                raw = dict(enumerate(f.samples[:140]))
                peak = max(raw, key=lambda c: raw[c] + rule.shift[c])
                if raw[peak] + rule.shift[peak] < THRESHOLD:
                    yield None
                else:
                    support = max((raw[c] for c in NEIGHBORS[peak] if not rule.shift[c]), default=None)
                    signal = evidence(raw, dict(enumerate(rule.shift)), frames[i - 1].samples[:140])
                    yield support, checks(*signal)[1]
            rule.step(f.scan, f.samples)


def main():
    for row in overlaps():
        print("Overlap (name, trial, scans, Home, both, screen mismatches)", *row)
    trials = [Trial(*args) for args in grid_recordings()]
    print("Ordinary and Three (taps, scans)")
    for t in trials:
        t.pulse(140, 1, level=THRESHOLD - 1)
    late = [t.pulse(140, 1, overlap=True) for t in trials if t.tap[0] < t.tap[1]]
    print("Home at retap", totals(late))
    for length in (1, 3):
        early = [t.pulse(140, length) for t in trials]
        print("Home before lift", length, totals(early))
        nearby = []
        for t, home in zip(trials, early, strict=True):
            results = t.nearby(length)
            nearby.extend(results.values())
            base = sum(t.screen[slice(*t.tap)])
            changed = sorted(c for c, (_, count) in results.items() if count != base)
            if changed or home[1] != base:
                print(t.exp, t.number, "baseline", base, "Home", home[1], "changed locations", changed)
            if length == 1 and base and not results[t.center][1]:
                print("Center pulse (raw neighbor, rises pass)", *t.onset())
        print("Nearby before lift", length, totals(nearby))


if __name__ == "__main__":
    main()
