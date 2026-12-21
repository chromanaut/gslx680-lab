"""Experiment 98. Compare a second scan with simultaneous rises at retap onset."""

from dataclasses import replace

from lab.coordinates import NOISE, THRESHOLD
from lab.distant_recovery import Distant
from lab.guarded_retaps import ScreenPause, compare, controls, grid_trials, pulse_trials, quiet_scans
from lab.pause_recovery import held
from lab.peaks import NEIGHBORS
from lab.recovery_rebounds import groups
from lab.retap_confirm import inject
from lab.retap_continuation import cases
from lab.retap_timing import rises


RULES = ("Independent", "Wait", "Two", "Three", "Strong")
CLEAR = (False,) * len(RULES)
ACTIVE = (True,) * len(RULES)


def peak_rises(raw, shifts, previous):
    """Locate the corrected peak, then measure changes on the raw screen."""
    peak = max(raw, key=lambda c: (raw[c] + shifts.get(c, 0), -c))
    if raw[peak] + shifts.get(peak, 0) < THRESHOLD:
        raise ValueError("missing corrected peak")
    return peak, rises(raw, raw.values(), previous)


def evidence(raw, shifts, previous):
    """Return the peak rise and the largest neighboring rises, excluding Home."""
    peak, delta = peak_rises(raw, shifts, previous)
    near = sorted((delta[j] for j in NEIGHBORS[peak] if j in raw), reverse=True)
    return delta[peak], near


def checks(peak, near):
    """Require simultaneous rises at the peak and two or three neighbors."""
    two = peak >= NOISE and len(near) >= 2 and near[1] >= NOISE
    three = two and len(near) >= 3 and near[2] >= NOISE // 2
    strong = three and near[2] >= NOISE
    return two, three, strong


def decide(last, peak, near):
    """Gate extra onsets only. Keep reporting a confirmed contact until clear."""
    two, three, strong = checks(peak, near)
    return True, last[0], last[2] or two, last[3] or three, last[4] or strong


def candidates(channels, frames):
    """Yield ordinary activity and the raw inputs for any extra report."""
    ordinary, distant, _, _, independent = compare(channels, frames)
    if any(a and not b for a, b in zip(ordinary, independent, strict=True)):
        raise ValueError("lost ordinary report")
    if ordinary == independent:
        for down in ordinary:
            yield down, None
        return

    # Reconstruct the winning correction before each scan. Distant takes
    # priority. Only its misses can use the independent fallback.
    live = Distant(channels, frames[0].scan - 1)
    nearby = ScreenPause(channels, frames[0].scan - 1)
    width = len(channels) - (channels[-1] == 140)
    for i, f in enumerate(frames):
        if ordinary[i] or not independent[i]:
            yield ordinary[i], None
        else:
            rule = live if distant[i] else nearby
            raw = dict(zip(channels[:width], f.samples[:width], strict=True))
            shift = dict(zip(channels, rule.shift, strict=True))
            yield False, (raw, shift)
        for rule in (live, nearby):
            rule.step(f.scan, f.samples)


def replay(channels, frames):
    reports = []
    for i, (ordinary, extra) in enumerate(candidates(channels, frames)):
        if extra is None:
            row = ACTIVE if ordinary else CLEAR
        else:
            raw, shift = extra
            row = decide(reports[-1], *evidence(raw, shift, frames[i - 1].samples[:len(raw)]))
        reports.append(row)
    return reports


def measure(channels, frames, tap):
    begin, end = tap
    rows = replay(channels, frames)
    if any(row != CLEAR for row in rows[end:]) or any(row not in (ACTIVE, CLEAR) for row in rows[:begin]):
        raise ValueError("changed reports outside retap")
    return tuple(map(sum, zip(*rows[begin:end], strict=True))) if begin < end else (0,) * len(RULES)


def totals(rows):
    return [(sum(v > 0 for v in column), sum(column)) for column in zip(*rows, strict=True)]


def injections():
    """Replay independent disturbances, keeping the real history before each."""
    for trial, (channels, frames, tap) in enumerate(controls(), 1):
        reports = replay(channels, frames)
        for i, raw, shift in quiet_scans(channels, frames, tap):
            if reports[i] != CLEAR:
                raise ValueError("expected a clear reference scan")
            last = reports[i - 1]
            for size in (1, 2, 3):
                for group in groups(shift, size):
                    # Every group triggers distant recovery on a clear scan.
                    changed = raw | dict.fromkeys(group, 0)
                    signal = evidence(changed, shift, frames[i - 1].samples[:-1])
                    yield trial, frames[i].scan, size, last[0], decide(last, *signal)


def perturbed_trials():
    """Vary the quiet pair from experiment 97 and shorten the real retap."""
    start, frames = held("distant-movement-a4lite")[1]
    begin = 407 - frames[0].scan
    pair = {62: 0, 66: NOISE + 1}
    for values, length in ((pair, 1), (pair, 2), (pair | {52: 0}, 1), (pair | {52: 0, 67: 0}, 1)):
        end = begin + length
        changed = [inject(start, f, values) for f in frames[begin:end]]
        trial = frames[:begin] + changed + [frames[end]]
        yield f"Cells: {len(values)}, scans: {length}", (start.channels, trial, (begin, end))

    i = 618 - frames[0].scan
    release = replace(frames[i + 1], samples=frames[i - 1].samples)
    yield "Shortened retap", (start.channels, frames[:i + 1] + [release], (i, i + 1))


def perturbations():
    for label, trial in perturbed_trials():
        yield label, measure(*trial)


def original():
    for name, start, frames, _ in cases():
        rows = replay(start.channels, frames)
        for f, row in zip(frames, rows, strict=True):
            if row not in (ACTIVE, CLEAR):
                yield name, f.scan, row


def main():
    print(*RULES)
    grid = [measure(ch, fs, tap) for _, _, ch, fs, tap in grid_trials()]
    print("Lite (taps, scans)", totals(grid))
    print("Marked with pulse (taps, scans)", totals(measure(*trial) for trial in pulse_trials()))
    print("Controls", [measure(*trial) for trial in controls()])
    print("Original starts, different scans", *original())
    for label, counts in perturbations():
        print(label, counts)
    returns = list(injections())
    for tail, label in ((False, "After clear"), (True, "After contact")):
        for n in (1, 2, 3):
            rows = [row for _, _, size, active, row in returns if size == n and active == tail]
            print(label, "cells:", n, *map(sum, zip(*rows, strict=True)))
    print("Three, new reports (bottom trial index, scan)",
          [(trial, scan) for trial, scan, _, tail, row in returns if not tail and row[3]])


if __name__ == "__main__":
    main()
