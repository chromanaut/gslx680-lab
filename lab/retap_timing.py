"""Experiment 71. Require nearby electrodes to rise together at contact onset."""

from statistics import median

from lab.coordinates import NOISE, THRESHOLD
from lab.lift_rebound import rebound
from lab.lift_replay import Projection, score
from lab.peaks import NEIGHBORS
from lab.retap_confirm import disturbances, inject
from lab.short_gap import MISS, SPLIT, model, recordings, replay as control


RULES = ("Every", "Third", "Fourth", "Strong", "Sustained")


def rises(channels, raw, previous):
    differences = [x - y for x, y in zip(raw, previous, strict=True)]
    drift = median(differences)
    return {c: d - drift for c, d in zip(channels, differences)}


def support(pair, rise):
    c, partner = pair
    return sorted((rise[k] for k in NEIGHBORS[c] if k != partner and k in rise), reverse=True)


def pairs(channels, raw, previous, shifts):
    """Apply experiment 70's Away check, then measure changes since the last scan."""
    for pair, peak, smaller, other, relative in candidates(channels, raw, previous, shifts):
        if all(abs(relative[j]) > NOISE for j in pair):
            yield pair, peak, smaller, other


def candidates(channels, raw, previous, shifts):
    """Expose corrected pairs before the distance check for continuation tests."""
    proposed = {c: d + s for c, d, s in zip(channels, raw, shifts, strict=True) if s}
    if max(proposed.values(), default=0) < THRESHOLD:
        return
    background = median(d for c, d in zip(channels, raw) if c not in proposed)
    relative = {c: d - background for c, d in zip(channels, raw)}
    rise = rises(channels, raw, previous)
    for c, peak in proposed.items():
        if peak < THRESHOLD:
            continue
        near = NEIGHBORS[c]
        for j in near:
            if proposed.get(j, 0) < NOISE:
                continue
            yield (c, j), peak, min(rise[c], rise[j]), support((c, j), rise), relative


def onset(rule, smaller, other):
    count = 2 if rule == "Fourth" else 1
    limit = NOISE if rule == "Strong" else NOISE // 2
    return smaller >= NOISE and len(other) >= count and other[count - 1] >= limit


def replay(start, frames, ordinary=None):
    if ordinary is None:
        ordinary = control(start, frames)
    width = start.width
    channels = start.channels[:width]
    provisional = model(start.channels, frames[0].scan - 1, allowance=NOISE)
    previous = None
    active = {rule: {} for rule in RULES}
    peaks = {rule: [] for rule in RULES}
    for f, base in zip(frames, ordinary.peaks, strict=True):
        raw = f.samples[:width]
        current = {rule: {} for rule in RULES}
        candidates = {}
        if previous is not None:
            for pair, peak, smaller, other in pairs(channels, raw, previous, provisional.shift[:width]):
                candidates[pair] = peak
                # Only this exact pair may carry a confirmation through a hold.
                for rule in RULES:
                    anchor = active[rule].get(pair)
                    if anchor is None or rule == "Every":
                        if onset(rule, smaller, other):
                            current[rule][pair] = previous
                    elif rule == "Sustained":
                        ongoing = support(pair, rises(channels, raw, anchor))
                        if ongoing and ongoing[0] >= NOISE // 2:
                            current[rule][pair] = anchor
                    else:
                        current[rule][pair] = anchor
        active = current
        for rule in RULES:
            peak = max((candidates[p] for p in active[rule]), default=0)
            peaks[rule].append(base if base >= THRESHOLD else max(base, peak))
        previous = raw
        provisional.step(f.scan, f.samples)
    return {rule: Projection(ordinary.state, ordinary.shifts, tuple(column), ordinary.home)
            for rule, column in peaks.items()}


def delayed(start, frames, quiet, delay):
    """Raise 67/77 first, then raise 62/72 after a specified number of scans."""
    changed = frames.copy()
    for i in range(quiet.start, quiet.stop):
        values = {67: -128, 77: -128}
        if i >= quiet.start + delay:
            for c in (62, 72):
                values[c] = frames[i].samples[start.channels.index(c)] + NOISE
        changed[i] = inject(start, frames[i], values)
    return changed


def stress(start, frames, *, project=replay):
    """Move the same disturbance through the measured quiet interval."""
    _, quiet = rebound(frames)
    indices = range(quiet.start, quiet.stop)
    together = delayed(start, frames, quiet, 0)
    pulse = delayed(start, frames, quiet, len(indices))
    pulse[quiet.start] = together[quiet.start]
    simulated = project(start, pulse)
    yield "One-scan neighbor pulse, active scans", [sum(r.screen[quiet]) for r in simulated.values()]

    delayed_hits = [0] * len(simulated)
    simultaneous_hits = [0] * len(simulated)
    for i in indices:
        # The pair always rises on scan 140. Delay only the other two.
        if i > quiet.start:
            reports = project(start, delayed(start, frames, quiet, i - quiet.start))
            for j, report in enumerate(reports.values()):
                delayed_hits[j] += any(report.screen[quiet])
        # Separately vary the onset of all four together. Score that scan alone.
        reports = project(start, frames[:i] + [together[i]])
        for j, report in enumerate(reports.values()):
            simultaneous_hits[j] += report.screen[-1]
    yield f"Delayed, trials with reports / {len(indices) - 1}", delayed_hits
    yield f"Simultaneous, onsets accepted / {len(indices)}", simultaneous_hits


def weakened(start, frames):
    changed = frames.copy()
    i = next(i for i, f in enumerate(frames) if f.scan == 140)
    changed[i] = inject(start, frames[i], {56: frames[i].samples[start.channels.index(56)] - 6})
    return changed


def main():
    cases = list(recordings())
    results = {}
    for name, start, frames, _ in cases:
        old = control(start, frames)
        results[name] = old, replay(start, frames, old)
    for rule in RULES:
        gains, taps, outside, losses = {}, [], 0, 0
        for name, _, frames, tap in cases:
            old, variants = results[name]
            new = variants[rule]
            if tap:
                taps.append(score(new, tap, tap[1] + 24)[0])
            for f, before, after in zip(frames, old.screen, new.screen, strict=True):
                if after and not before:
                    gains.setdefault(name, []).append(f.scan)
                    outside += not f.down
                losses += before and not after
            if name == SPLIT:
                hold = sum(new.screen[-16:])
        print(f"{rule}: {sum(taps)}/{len(taps)} retaps, hold {hold}/16, "
              f"+{sum(map(len, gains.values()))}/-{losses}, {outside} outside reference")
        print(gains)

    print("Simulated active scans:", *RULES)
    for name, start, frames, tap in cases:
        for label, changed, span in disturbances(name, start, frames):
            reports = replay(start, changed)
            print(label, *(sum(r.screen[span]) for r in reports.values()))
        if name == SPLIT:
            for label, counts in stress(start, frames):
                print(label, *counts)
        if name == MISS:
            reports = replay(start, weakened(start, frames))
            print("Weakened tap, active scans / 4", *(sum(r.screen[slice(*tap)]) for r in reports.values()))


if __name__ == "__main__":
    main()
