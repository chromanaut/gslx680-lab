"""Experiment 107. Check for false reports after lift without a retap."""

from collections import Counter
from dataclasses import dataclass
from itertools import combinations

from lab.coordinates import THRESHOLD
from lab.distant_recovery import Distant
from lab.guarded_retaps import ScreenPause, grid_recordings
from lab.held import Frame
from lab.home_pause import pulse
from lab.partial_rise import Window, disturbed, replay
from lab.pause_recovery import project
from lab.retap_confirm import inject
from lab.retap_home import Trial
from lab.retap_neighbor_rise import independent_rise
from lab.retap_reference import Reference
from lab.retap_rises import totals


def recordings():
    for args in grid_recordings():
        begin, end = args[-1]
        if begin == end:
            yield Trial(*args)


@dataclass
class Control:
    trial: Trial
    home: bool
    frames: list[Frame]
    path: str
    shifts: dict[int, int]
    first: int
    reports: tuple[int, int]

    def windows(self, cells, *, distant_limit=None):
        """Replay independent starts, keeping history within each disturbance."""
        if not cells or not set(cells) <= self.shifts.keys():
            raise ValueError("expected corrected screen electrodes")
        crosses = max(self.shifts[c] for c in cells) >= THRESHOLD
        guarded = self.home or self.path == "nearby"
        for i in range(self.first, len(self.frames)):
            run = self.frames[i:i + 3]
            if not crosses:
                # Even a return to zero cannot propose a contact here.
                for length in range(1, len(run) + 1):
                    yield Window(cells, run[0].scan, length, (0, 0), None)
                continue
            anchor = self.frames[i - 1].samples[:140]
            rules = tuple(Reference(True, anchor, retain_partial=partial, distant_limit=distant_limit)
                          for partial in (False, True))
            for length, counts in disturbed(rules, run, self.shifts, cells, require_neighbor=guarded):
                yield Window(cells, run[0].scan, length, counts, None)

    def check(self, window, *, model=replay):
        """Check a single window against replay from startup, including the quiet tail."""
        frames = self.frames.copy()
        first = window.scan - frames[0].scan
        end = first + window.length
        for i in range(first, end):
            frames[i] = inject(self.trial.start, frames[i], dict.fromkeys(window.cells, 0))
        rows = model(self.trial.start.channels, frames)
        if any(any(row) for row in rows[self.trial.lift:first] + rows[end:]):
            raise ValueError("activity outside the injected window")
        if tuple(map(sum, zip(*rows[first:end], strict=True))) != window.reports:
            raise ValueError("full replay disagrees with window")


def prepare(t, home):
    """Resolve the correction path and verify the assumptions for independent windows."""
    if t.tap != (len(t.frames), len(t.frames)):
        raise ValueError("expected a recording without a retap")
    frames = pulse(t, t.lift - 1, 1) if home else t.frames
    channels = t.start.channels
    ordinary = project(frames, 140, pause=False)
    if any(ordinary.shifts) or any(ordinary.screen[t.lift:]):
        raise ValueError("expected ordinary recovery to stay clear")
    distant = Distant(channels, frames[0].scan - 1, pause_home=True)
    nearby = ScreenPause(channels, frames[0].scan - 1, pause_home=True)
    for i, f in enumerate(frames):
        if home and i == t.lift - 1:
            if distant.state or f.scan > distant.last_scan or max(f.samples[:140]) >= THRESHOLD:
                raise ValueError("expected Home alone during pending recovery")
        distant.step(f.scan, f.samples)
        nearby.step(f.scan, f.samples)
    rows = replay(channels, frames)[t.lift:]
    reports = tuple(map(sum, zip(*rows, strict=True)))
    if any(distant.shift):
        if distant.shift != nearby.shift or distant.state != nearby.state:
            raise ValueError("cannot assume distant priority with different corrections")
        rule, path = distant, "distant"
    elif not any(nearby.shift):
        return Control(t, home, frames, "none", {}, len(frames), reports)
    elif nearby.blocked:
        rule, path = nearby, "nearby"
    else:
        raise ValueError("expected nearby correction after a prior contact")
    shifts = {c: v for c, v in enumerate(rule.shift) if v}
    first = rule.state + 2 - frames[0].scan
    # The first window starts after the one-scan follow-up. Its preceding
    # sample must be clear even with all final corrections applied.
    if 140 in shifts or not t.lift < first < len(frames):
        raise ValueError("expected a settled screen correction after lift")
    for f in frames[first - 1:]:
        if any(f.samples[c] + v >= THRESHOLD for c, v in shifts.items()):
            raise ValueError("cannot assume the preceding scan is clear")
    return Control(t, home, frames, path, shifts, first, reports)


def main():
    counts = Counter()
    print("Every-scan and partial-rise reports")
    for t in recordings():
        print("Recording", t.exp, t.number, "post-lift", len(t.frames) - t.lift,
              "recorded reports", sum(f.point is not None for f in t.frames[t.lift:]))
        for home in (False, True):
            control = prepare(t, home)
            print("Home", home, control.path, control.shifts, "before injection", control.reports)
            for size in range(1, len(control.shifts) + 1):
                for cells in combinations(control.shifts, size):
                    rows = list(control.windows(cells))
                    counts[home, control.path] += len(rows)
                    if size == len(control.shifts):
                        # First and last complete three-scan windows.
                        control.check(next(w for w in rows if w.length == 3))
                        control.check(next(w for w in reversed(rows) if w.length == 3))
                    if any(any(w.reports) for w in rows):
                        print("Active group", cells, "windows and scans", totals(w.reports for w in rows))
                        rises = []
                        for i in range(control.first, len(control.frames)):
                            raw = dict(enumerate(control.frames[i].samples[:140])) | dict.fromkeys(cells, 0)
                            previous = control.frames[i - 1].samples[:140]
                            rises.append(independent_rise(raw, control.shifts, previous))
                        print("Strongest uncorrected rise at onset", max(rises))
    for (home, path), count in sorted(counts.items()):
        print("Windows", home, path, count)


if __name__ == "__main__":
    main()
