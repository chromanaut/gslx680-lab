"""Experiment 97. Require raw support for a retap restored after screen activity."""

from dataclasses import dataclass

from lab.baseline import starts
from lab.coordinates import NOISE, THRESHOLD
from lab.distant_recovery import Distant, distant
from lab.grid_recovery import center_contact
from lab.held import GRID_RETAPS, MOVEMENT_CUES, SECOND_CONTACT
from lab.pause_recovery import held, project, with_edge
from lab.peaks import NEIGHBORS
from lab.recovery import CLOSED
from lab.recovery_rebounds import groups
from lab.second_contact import BOTTOM
from lab.retap_confirm import inject
from lab.retap_continuation import cases
from lab.short_gap import wide_tap


class ScreenPause(Distant):
    """Allow nearby screen corrections, retaining Home and overflow protections."""

    def block_screen(self, delta):
        # Distant has already excluded Home. Keep every screen cell eligible.
        return


def support(raw, shifts):
    """Check the strongest corrected peak against the uncorrected grid."""
    peak = max(raw, key=lambda c: (raw[c] + shifts.get(c, 0), -c))
    if raw[peak] + shifts.get(peak, 0) < THRESHOLD:
        return False, False
    # Older captures include only a band. Never infer support outside it.
    near = [c for c in NEIGHBORS[peak] if c in raw and raw[c] > NOISE]
    return raw[peak] > NOISE or bool(near), any(not shifts.get(c) for c in near)


@dataclass(frozen=True)
class Reports:
    screen: tuple[bool, ...]
    independent: tuple[bool, ...]
    home: tuple[bool, ...]


def replay(channels, frames):
    """After a screen press, require raw support for each newly active scan."""
    rule = ScreenPause(channels, frames[0].scan - 1)
    width = len(channels) if rule.bezel is None else rule.bezel
    screen, independent, home = [], [], []
    for f in frames:
        # Read before stepping. A new shift takes effect on the following scan.
        row = f.samples[:width]
        active = max(row) >= THRESHOLD
        separate = active
        if not active and any(rule.shift[:width]):
            raw = dict(zip(channels[:width], row, strict=True))
            shifts = dict(zip(channels[:width], rule.shift[:width], strict=True))
            # A prior screen press excludes Home even when all screen
            # electrodes remain eligible. Only then do we need support.
            if rule.blocked:
                active, separate = support(raw, shifts)
            else:
                # Before any screen report, preserve ordinary held-start recovery.
                active = separate = any(raw[c] + shifts[c] >= THRESHOLD for c in raw)
        screen.append(active)
        independent.append(separate)
        home.append(rule.bezel is not None and f.samples[-1] + rule.shift[-1] >= THRESHOLD)
        rule.step(f.scan, f.samples)
    return Reports(tuple(screen), tuple(independent), tuple(home))


def compare(channels, frames):
    """Compare screen presence only. Fallback keeps every distant report."""
    ordinary = project(frames, len(channels) - (channels[-1] == 140), pause=False)
    live = distant(channels, frames)
    guarded = replay(channels, frames)
    if guarded.home != ordinary.home or live.home != ordinary.home:
        raise ValueError("changed Home reports")
    baseline = live.screen
    fallback = tuple(a or b for a, b in zip(baseline, guarded.screen, strict=True))
    independent = tuple(a or b for a, b in zip(baseline, guarded.independent, strict=True))
    return ordinary.screen, baseline, guarded.screen, fallback, independent


def measure(channels, frames, tap):
    begin, end = tap
    runs = compare(channels, frames)
    for run in runs[1:]:
        if run[:begin] != runs[0][:begin] or run[end:] != runs[0][end:]:
            raise ValueError("changed activity outside retap")
    return tuple(sum(run[begin:end]) for run in runs)


def grid_placements():
    recordings = ((90, "grid-lifts", GRID_RETAPS), (94, "distant-lifts", GRID_RETAPS),
                  (96, "distant-movement", (True,) * len(MOVEMENT_CUES)))
    for exp, name, schedule in recordings:
        segments = list(starts(name + "-a4lite"))
        rounds = zip(segments[::2], segments[1::2], schedule, strict=True)
        for n, ((_, placement), (start, frames), retap) in enumerate(rounds, 1):
            center, down = center_contact(start, frames)
            lift = down.index(False)
            begin, end = wide_tap(frames) if retap else (len(frames),) * 2
            if down[lift:] != [begin <= i < end for i in range(lift, len(frames))]:
                raise ValueError("unexpected reference activity")
            yield placement, (exp, n, start, frames, center, lift, (begin, end))


def grid_recordings():
    for _, recording in grid_placements():
        yield recording


def grid_trials():
    for exp, n, start, frames, _, _, tap in grid_recordings():
        yield exp, n, start.channels, frames, tap


def full_grid():
    for exp, n, channels, frames, tap in grid_trials():
        yield exp, n, tap[1] - tap[0], measure(channels, frames, tap)


def pulse_trials():
    for name in ("follow-touch-a4", "centered-retaps-a4"):
        for start, frames in held(name):
            tap = wide_tap(frames)
            data = with_edge(start, frames[:tap[1] + 24], {frames[0].scan: THRESHOLD})
            yield (0,) + start.channels, data, tap


def marked():
    for trial in pulse_trials():
        yield measure(*trial)


def controls():
    """The same quiet intervals and bottom proxies as experiment 88."""
    for name in ("second-contact-a4lite", "lift-control-a4"):
        for n, (start, frames) in enumerate(held(name)):
            if name == "second-contact-a4lite" and not SECOND_CONTACT[n]:
                continue
            peaks = {f.scan: f.screen_peak for f in frames if f.point and f.point[1] >= BOTTOM}
            if peaks:
                tap = wide_tap(frames) if name == "second-contact-a4lite" else (len(frames),) * 2
                yield (0,) + start.channels, with_edge(start, frames, peaks), tap


def quiet_scans(channels, frames, tap):
    """Only inject a disturbance after both corrections are final."""
    guarded = ScreenPause(channels, frames[0].scan - 1)
    live = Distant(channels, frames[0].scan - 1)
    begin, end = tap
    for i, f in enumerate(frames):
        if live.state not in (0, CLOSED) and f.scan > live.state + 1 and not begin <= i < end:
            if live.state != guarded.state or live.shift != guarded.shift or not guarded.blocked:
                raise ValueError("expected identical shifts after bottom activity")
            raw = dict(zip(channels[:-1], f.samples[:-1], strict=True))
            shift = {c: v for c, v in zip(channels[:-1], live.shift[:-1], strict=True) if v}
            if any(raw[c] + shift.get(c, 0) >= THRESHOLD for c in raw):
                raise ValueError("expected a clear screen")
            yield i, raw, shift
        for rule in (live, guarded):
            rule.step(f.scan, f.samples)


def rebounds(channels, frames, tap):
    counts = [[0, 0] for _ in range(3)]
    for _, raw, shift in quiet_scans(channels, frames, tap):
        for size, totals in enumerate(counts, 1):
            for group in groups(shift, size):
                accepted, _ = support(raw | dict.fromkeys(group, 0), shift)
                totals[0] += 1
                totals[1] += accepted
    return counts


def missed():
    """Change one or two cells on a quiet scan before the missed round 2 tap."""
    start, frames = held("distant-movement-a4lite")[1]
    index = 407 - frames[0].scan
    for changes in ({62: 0}, {62: NOISE}, {62: NOISE + 1}, {62: 0, 66: NOISE}, {62: 0, 66: NOISE + 1}):
        trial = frames[:index] + [inject(start, frames[index], changes)]
        yield changes, tuple(r[-1] for r in compare(start.channels, trial))


def changes():
    for name, start, frames, tap in cases():
        ordinary, _, _, fallback, independent = compare(start.channels, frames)
        for i, f in enumerate(frames):
            if not ordinary[i] and fallback[i]:
                if not tap or not tap[0] <= i < tap[1]:
                    raise ValueError(f"{name} extra report at {f.scan}")
                yield name, f.scan, independent[i]


def main():
    print("Screen scans: ordinary, distant, raw support, fallback, independent fallback")
    for exp, n, length, counts in full_grid():
        print(exp, n, "reference", length, counts)
    print("Marked A4 with early pulse (taps, scans)",
          [(sum(v > 0 for v in group), sum(group)) for group in zip(*marked(), strict=True)])
    injections = []
    for channels, frames, tap in controls():
        print("Bottom replay", measure(channels, frames, tap))
        injections.append(rebounds(channels, frames, tap))
    for size, rows in enumerate(zip(*injections, strict=True), 1):
        print("Return to zero", size, "cells, distant and raw support", *map(sum, zip(*rows, strict=True)))
    print("Round 2, scan 407", *missed())
    print("Original starts, added scans and independent support", *changes())


if __name__ == "__main__":
    main()
