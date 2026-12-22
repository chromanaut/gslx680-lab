"""Experiment 123. Replay nearby recovery with a single correction history."""

from dataclasses import dataclass
from typing import NamedTuple

from lab.coordinates import THRESHOLD
from lab.guard_paths import full_grids, point, steps, sweep
from lab.pause_recovery import Pause
from lab.recovery import Recovery
from lab.retap_reference import Reference


class Report(NamedTuple):
    ordinary: bool
    screen: bool
    home: bool
    position: tuple[int, int] | None


class Single(Pause):
    """One five-scan history and one set of shifts, with a sticky pause flag."""

    def __init__(self, channels, baseline):
        self.channels = channels
        self.width = len(channels) - (channels[-1] == 140)
        self.paused = False
        self.reference = Reference(True, distant_limit=24)
        super().__init__(len(channels), stable=5, window=1024, join=True, baseline=baseline,
                         bezel=self.width if channels[-1] == 140 else None)

    def changes(self):
        proposed = list(super().changes())
        if self.paused and self.bezel is not None:
            # An excluded Home electrode must still count toward overflow,
            # including the union with the initial group on the follow-up.
            count = sum(bool(a or b) for a, b in zip(self.shift, proposed, strict=True))
            if count <= 12:
                proposed[self.bezel] = 0
        return proposed

    def report(self, scan, samples):
        if not self.state and scan <= self.last_scan and max(samples) >= THRESHOLD:
            self.paused = True
        raw = samples[:self.width]
        corrected = tuple(d + s for d, s in zip(samples, self.shift, strict=True))
        home = self.bezel is not None and corrected[self.bezel] >= THRESHOLD
        # Before the first pause, shifts are identical to ordinary recovery.
        # A pause closes ordinary recovery permanently with all shifts zero.
        levels = raw if self.paused else corrected[:self.width]
        ordinary = max(levels) >= THRESHOLD
        extra = None
        if self.paused and not ordinary and max(corrected[:self.width]) >= THRESHOLD:
            levels = corrected[:self.width]
            extra = (dict(zip(self.channels[:self.width], raw, strict=True)),
                     dict(zip(self.channels, self.shift, strict=True)), True)
        screen = self.reference.step(raw, ordinary, extra)
        position = point(levels) if screen and self.width == 140 else None
        # A correction takes effect on the next scan. Even a rejected peak
        # can prevent a follow-up addition, so use the original input here.
        self.step(scan, samples)
        return Report(ordinary, screen, home, position)


@dataclass
class Audit:
    runs: int = 0
    scans: int = 0
    home: int = 0
    ordinary: int = 0
    added: int = 0
    positions: int = 0
    moved_if_corrected: int = 0

    def compare(self, start, frames):
        """Check against experiment 122. Only this verifier runs parallel histories."""
        self.runs += 1
        baseline = frames[0].scan - 1
        candidate = Single(start.channels, baseline)
        five = Recovery(len(start.channels), stable=5, window=1024, join=True,
                        baseline=baseline, bezel=start.width if start.channels[-1] == 140 else None)
        rows = []
        for f, (reports, choices) in zip(frames, steps(start, frames), strict=True):
            ordinary, near = reports[0], reports[-1]
            levels = [d + s for d, s in zip(f.samples, five.shift, strict=True)]
            home = five.bezel is not None and levels[five.bezel] >= THRESHOLD
            five.step(f.scan, f.samples)
            position = None
            if near and start.width == 140:
                if not ordinary:
                    raw, shifts, _ = choices[-1]
                    levels = [raw[c] + shifts[c] for c in range(140)]
                position = point(levels[:140])
                if ordinary and candidate.paused:
                    # How often would applying the resumed shifts to an
                    # already visible contact move its reported location?
                    shifted = [f.samples[c] + candidate.shift[c] for c in range(140)]
                    self.moved_if_corrected += point(shifted) != position
            expected = Report(ordinary, near, home, position)
            observed = candidate.report(f.scan, f.samples)
            if observed != expected:
                raise ValueError(f"run {self.runs} scan {f.scan}: {observed} != {expected}")
            rows.append((ordinary, near, observed.screen))
            self.scans += 1
            self.home += home
            self.ordinary += ordinary
            self.added += near and not ordinary
            self.positions += position is not None
        return tuple(zip(*rows, strict=True))


def main():
    audit = Audit()
    sweep(audit.compare, ("Five", "Near", "Single"))
    print("Including simulations", audit)
    original = Audit()
    for _, _, start, frames in full_grids():
        original.compare(start, frames)
    print("Original full grids only", original)


if __name__ == "__main__":
    main()
