"""Experiment 85. Restart the five-scan lift check after a reported contact."""

from lab.baseline import starts
from lab.centered_retaps import Sample, reference_values
from lab.coordinates import THRESHOLD
from lab.home import BOTTOM_ROW
from lab.lift_replay import project_with
from lab.recovery import Recovery
from lab.retap_confirm import inject
from lab.retap_continuation import cases
from lab.short_gap import replay, wide_tap


class Pause(Recovery):
    """Replay only. Do not extend the deadline or reopen an existing decision."""

    def step(self, scan, delta):
        # Before correction all shifts are zero, including Home.
        if not self.state and scan <= self.last_scan and max(delta) >= THRESHOLD:
            self.history.clear()
            return max(delta)
        return super().step(scan, delta)


def project(frames, width, *, pause=True):
    rule = Pause if pause else Recovery
    count = len(frames[0].samples)
    if count not in (width, width + 1):
        raise ValueError("expected screen channels and optional Home")
    recovery = rule(count, stable=5, window=1024, join=True, baseline=frames[0].scan - 1,
                    bezel=width if count == width + 1 else None)
    return project_with(frames, recovery, width)


def with_edge(start, frames, peaks):
    """Represent remote reports on one extra electrode, leaving Home last."""
    if 0 in start.channels or start.channels[-1] != 140:
        raise ValueError("need unrecorded bottom row and independent Home")
    return [Sample(f.scan, (peaks.get(f.scan, 0),) + f.samples) for f in frames]


def retaps(trials, before=None):
    """One pulse at startup or a specified number of scans before the tap."""
    for start, frames in trials:
        begin, end = wide_tap(frames)
        i = 0 if before is None else begin - before
        if not 0 <= i < begin:
            raise ValueError("pulse must precede the retap")
        rows = with_edge(start, frames, {frames[i].scan: THRESHOLD})
        tap = slice(begin, end)
        counts = []
        for pause in (False, True):
            result = project(rows, start.width + 1, pause=pause)
            if (any(result.home) or not result.screen[i] or sum(result.screen[:begin]) != 1
                    or any(result.screen[end:end + 24])):
                raise ValueError("unexpected activity outside tap or missing edge report")
            counts.append(sum(result.screen[tap]))
        yield tuple(counts)


def lifts(trials):
    """Keep the entire sequence of reported bottom peaks, including gaps."""
    for start, frames in trials:
        peaks = {f.scan: f.screen_peak for f in frames
                 if isinstance(f.point, tuple) and f.point[1] >= BOTTOM_ROW}
        rows = with_edge(start, frames, peaks)
        ordinary = project(rows, start.width + 1, pause=False)
        if (ordinary.state != start.rule.state or ordinary.screen != tuple(f.point is not None for f in frames)
                or any(ordinary.home)):
            raise ValueError("ordinary replay differs from recorded lift control")
        resumed = project(rows, start.width + 1)
        if resumed.screen != ordinary.screen or resumed.home != ordinary.home:
            raise ValueError("changed lift-control reports")
        yield len(peaks), ordinary.state, resumed.state


def clean_baselines(trials):
    """Reconstruct ordinary touches against the matching untouched bank."""
    for start, frames in trials:
        rows = [Sample(f.scan, tuple(reference_values(start, f))) for f in frames]
        result = project(rows, start.width)
        if (any(result.shifts) or result.screen != tuple(f.down for f in frames)
                or result.home != tuple(f.bezel >= THRESHOLD for f in frames)):
            raise ValueError("unexpected correction or activity on an untouched baseline")
        yield min(min(row.samples) for row in rows)


def changes(recordings):
    """Compare decisions and report changes across the original 97 starts."""
    for name, start, frames, _ in recordings:
        base = replay(start, frames)
        candidate = project(frames, start.width)
        if base != candidate:
            changed = [(f.scan, b) for f, a, b in zip(frames, base.screen, candidate.screen, strict=True)
                       if a != b]
            home = [f.scan for f, a, b in zip(frames, base.home, candidate.home, strict=True) if a != b]
            yield name, base.state, candidate.state, changed, home


def late_rebound(start, frames):
    """Change one quiet sample after the extra correction in centered trial six."""
    i = next(i for i, f in enumerate(frames) if f.scan == 136)
    if frames[i].down or frames[i].point is not None:
        raise ValueError("expected a quiet sample")
    for values in ({62: -416}, {62: -415}, {62: 0}, {52: 0, 62: 0}):
        trial = frames.copy()
        trial[i] = inject(start, frames[i], values)
        yield values, replay(start, trial).peaks[i], project(trial, start.width).peaks[i]


def held(log):
    return list(starts(log))[1::2]


def main():
    centered = held("centered-retaps-a4")
    taps = held("follow-touch-a4") + centered
    controls = held("lift-control-a4") + held("lift-control-repeat-a4")
    print("Pulse before retap | ordinary taps, scans | pause taps, scans")
    for before in (None, 7, 6, 5, 4, 3, 2, 1):
        counts = zip(*retaps(taps, before), strict=True)
        print(before or "Startup", *[(sum(n > 0 for n in group), sum(group)) for group in counts])
    rows = list(lifts(controls))
    print(len(rows), "lift controls, unchanged reports. Edge scans, old and new states:")
    print([row for row in rows if row[0]])
    print("Lowest untouched-reference difference", min(clean_baselines(taps + controls)))
    print("Changed starts, old and new states, changed screen and Home scans (65535 closed, 0 pending)")
    for change in changes(cases()):
        print(*change)
    print("Centered trial 6, scan 136, injected values and screen peaks")
    for rebound in late_rebound(*centered[5]):
        print(*rebound)


if __name__ == "__main__":
    main()
