"""Experiment 86. Exclude earlier contacts and their neighbors from lift recovery."""

from lab.centered_retaps import Sample, reference_values
from lab.coordinates import THRESHOLD
from lab.home import BOTTOM_ROW
from lab.lift_replay import project_with
from lab.pause_recovery import Pause, held, project, with_edge
from lab.peaks import NEIGHBORS
from lab.recovery import CLOSED
from lab.retap_confirm import inject
from lab.retap_continuation import cases
from lab.short_gap import wide_tap


class Distant(Pause):
    """Keep all above-threshold channels and their physical neighbors ineligible."""

    def __init__(self, channels, baseline, *, pause_home=False):
        self.pause_home = pause_home
        self.channels = channels
        self.blocked = set()
        self.overflow = False
        super().__init__(len(channels), stable=5, window=1024, join=True, baseline=baseline,
                         bezel=len(channels) - 1 if channels[-1] == 140 else None)

    def step(self, scan, delta):
        if not self.state and scan <= self.last_scan and max(delta) >= THRESHOLD:
            # Home always stays ineligible after a report, even if recovery resumes.
            if not self.pause_home and self.bezel is not None and delta[self.bezel] >= THRESHOLD:
                self.state = CLOSED
                return max(delta)
            self.blocked.add(140)
            self.block_screen(delta)
        return super().step(scan, delta)

    def block_screen(self, delta):
        for c, value in zip(self.channels, delta, strict=True):
            if c != 140 and value >= THRESHOLD:
                self.blocked.add(c)
                self.blocked.update(NEIGHBORS[c])

    def changes(self):
        proposed = list(super().changes())
        # Preserve the ordinary overflow check before excluding channels.
        if sum(bool(a or b) for a, b in zip(self.shift, proposed, strict=True)) > 12:
            self.overflow = True
            return proposed
        if not self.blocked:
            return proposed
        return [0 if c in self.blocked else v for c, v in zip(self.channels, proposed, strict=True)]


def distant(channels, frames):
    rule = Distant(channels, frames[0].scan - 1)
    width = rule.bezel if rule.bezel is not None else len(channels)
    return project_with(frames, rule, width)


def compare(channels, frames):
    width = len(channels) - 1 if channels[-1] == 140 else len(channels)
    return project(frames, width, pause=False), project(frames, width), distant(channels, frames)


def edge_runs(start, frames, peaks):
    # With the first two rows absent, every bottom position is equally
    # distant for this one-neighborhood exclusion. Use 0 as in experiment 85.
    if min(start.channels) < 20:
        raise ValueError("recorded band too close to synthetic bottom electrode")
    return compare((0,) + start.channels, with_edge(start, frames, peaks))


def retaps(trials, before=None):
    for start, frames in trials:
        begin, end = wide_tap(frames)
        i = 0 if before is None else begin - before
        if not 0 <= i < begin:
            raise ValueError("pulse must precede retap")
        runs = edge_runs(start, frames, {frames[i].scan: THRESHOLD})
        for result in runs:
            if (not result.screen[i] or sum(result.screen[:begin]) != 1
                    or any(result.screen[end:end + 24]) or any(result.home)):
                raise ValueError("unexpected activity around retap")
        yield tuple(sum(r.screen[begin:end]) for r in runs)


def lifts(trials):
    """On affected controls probe one channel after the last possible addition."""
    for number, (start, frames) in enumerate(trials, 1):
        peaks = {f.scan: f.screen_peak for f in frames
                 if isinstance(f.point, tuple) and f.point[1] >= BOTTOM_ROW}
        runs = edge_runs(start, frames, peaks)
        expected = tuple(f.scan in peaks for f in frames)
        if any(r.screen != expected or any(r.home) for r in runs):
            raise ValueError("changed lift reports")
        if not peaks:
            if not runs[0] == runs[1] == runs[2]:
                raise ValueError("changed clean control")
            continue
        ordinary, pause, guarded = runs
        if ordinary.state != CLOSED or pause != guarded or guarded.state in (0, CLOSED):
            raise ValueError("unexpected edge recovery")
        local = project(frames, start.width, pause=False)
        if local.state != guarded.state or local.shifts != guarded.shifts[1:]:
            raise ValueError("different correction without edge reports")
        scan = guarded.state + 2
        i = scan - frames[0].scan
        if frames[i].scan != scan or frames[i].down or frames[i].point is not None:
            raise ValueError("expected a quiet scan after correction")
        # Skip the extra electrode. Change just the largest applied shift's input.
        amount, channel = max(zip(guarded.shifts[1:], start.channels, strict=True))
        raw = frames[i].samples[start.channels.index(channel)]
        outputs = []
        for value in (THRESHOLD - amount - 1, THRESHOLD - amount):
            changed = frames.copy()
            changed[i] = inject(start, frames[i], {channel: value})
            peaks_with_edge = tuple(r.peaks[i] for r in edge_runs(start, changed, peaks))
            without_edge = project(changed, start.width, pause=False).peaks[i]
            outputs.append((*peaks_with_edge, without_edge))
        tail = guarded.peaks[i:]
        yield number, len(peaks), scan, channel, amount, raw, len(tail), max(tail), outputs


def rebound(start, frames):
    i = next(i for i, f in enumerate(frames) if f.scan == 136)
    for values in ({62: -416}, {62: -415}, {62: 0}, {52: 0, 62: 0}):
        changed = frames.copy()
        changed[i] = inject(start, frames[i], values)
        yield values, tuple(r.peaks[i] for r in compare(start.channels, changed))


def drops():
    """Return to zero after an ordinary press and five negative readings."""
    channels = (66, 52, 62, 2, 7, 140)
    for label, pair in (("near", (52, 62)), ("Home", (140,)), ("far", (2, 7))):
        contact = (300, 0, 0, 0, 0, 0)
        drop = tuple(-244 if c in pair else 0 for c in channels)
        frames = [Sample(i, row) for i, row in enumerate([contact] + [drop] * 5 + [(0,) * 6], 17)]
        yield label, tuple((r.screen[-1], r.home[-1]) for r in compare(channels, frames))


def original(recordings):
    for name, start, frames, _ in recordings:
        current, pause, guarded = compare(start.channels, frames)
        if guarded.screen != current.screen or guarded.home != current.home:
            raise ValueError(f"changed reports in {name}")
        if current != guarded or current != pause:
            yield name, current.state, pause.state, guarded.state


def ordinary_contacts(trials):
    for start, frames in trials:
        rows = [Sample(f.scan, tuple(reference_values(start, f))) for f in frames]
        if any(distant(start.channels, rows).shifts):
            raise ValueError("correction with untouched calibration")
    return len(trials)


def main():
    centered = held("centered-retaps-a4")
    taps = held("follow-touch-a4") + centered
    controls = held("lift-control-a4") + held("lift-control-repeat-a4")
    print("Current, pause, distant. Pulse timing, then (taps, active scans)")
    for before in (None, 7, 6, 5, 4, 3, 2, 1):
        groups = zip(*retaps(taps, before), strict=True)
        print(before or "Startup", *[(sum(n > 0 for n in group), sum(group)) for group in groups])
    print("Changed decisions (65535 closed, 0 pending)", *original(cases()), sep="\n")
    print("Centered 6, scan 136, input and peaks", *rebound(*centered[5]), sep="\n")
    print("Return after drop (screen, Home)", *drops(), sep="\n")
    print("Trial, edge reports, scan, channel, shift, raw, tail length and max, injected peaks")
    print("Fourth peak in each group: current rule without edge reports")
    for row in lifts(controls):
        print(*row)
    print(ordinary_contacts(taps + controls), "untouched baselines without corrections")


if __name__ == "__main__":
    main()
