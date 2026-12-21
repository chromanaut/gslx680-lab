"""Experiment 70. Check the returning signal before using a provisional lift."""

from dataclasses import replace
from statistics import median

from lab.coordinates import NOISE, THRESHOLD
from lab.lift_rebound import rebound
from lab.lift_replay import Projection, score
from lab.peaks import NEIGHBORS
from lab.short_gap import MISS, SPLIT, model, recordings


RULES = ("Five", "Pair", "Away", "Positive", "Third", "Fourth")


def confirmed(channels, raw, shift, ordinary, anchor):
    """Only add evidence to a quiet screen. Inputs exclude Home."""
    peaks = dict.fromkeys(RULES, ordinary)
    if ordinary >= THRESHOLD:
        return peaks
    proposals = {c: d + s for c, d, s in zip(channels, raw, shift, strict=True) if s}
    if max(proposals.values(), default=0) < THRESHOLD:
        return peaks

    # Estimate common movement without the proposed electrodes.
    background = median(d for c, d in zip(channels, raw) if c not in proposals)
    relative = {c: d - background for c, d in zip(channels, raw)}
    changes = [x - y for x, y in zip(raw, anchor, strict=True)]
    drift = median(changes)
    rising = {c for c, d in zip(channels, changes) if d - drift >= NOISE // 2}
    for c, peak in proposals.items():
        if peak < THRESHOLD:
            continue
        near = NEIGHBORS[c]
        partners = [j for j in near if proposals.get(j, 0) >= NOISE]
        if not partners:
            continue
        peaks["Pair"] = max(peaks["Pair"], peak)
        if relative[c] < -NOISE and any(relative.get(j, 0) >= NOISE // 2 for j in near):
            peaks["Positive"] = max(peaks["Positive"], peak)
        for partner in partners:
            if abs(relative[c]) <= NOISE or abs(relative[partner]) <= NOISE:
                continue
            peaks["Away"] = max(peaks["Away"], peak)
            extra = sum(j != partner and j in rising for j in near)
            if extra:
                peaks["Third"] = max(peaks["Third"], peak)
            if extra >= 2:
                peaks["Fourth"] = max(peaks["Fourth"], peak)
    return peaks


def replay(start, frames):
    """Run both histories independently. No report can feed back into either."""
    width = start.width
    baseline = frames[0].scan - 1
    strict = model(start.channels, baseline)
    provisional = model(start.channels, baseline, allowance=NOISE)
    anchor = None
    peaks = {rule: [] for rule in RULES}
    home = []
    for f in frames:
        raw = f.samples[:width]
        ordinary = max(0, *(v + s for v, s in zip(raw, strict.shift[:width], strict=True)))
        home.append(strict.bezel is not None and f.samples[width] + strict.shift[width] >= THRESHOLD)
        reports = confirmed(start.channels[:width], raw, provisional.shift[:width], ordinary, anchor)
        for label, peak in reports.items():
            peaks[label].append(peak)
        strict.step(f.scan, f.samples)
        provisional.step(f.scan, f.samples)
        if f.scan == provisional.state and f.scan <= provisional.last_scan:
            anchor = raw
    # State and persistent corrections always belong to the ordinary path.
    return {label: Projection(strict.state, tuple(strict.shift), tuple(column), tuple(home))
            for label, column in peaks.items()}


def inject(start, frame, changes):
    samples = list(frame.samples)
    for c, value in changes.items():
        samples[start.channels.index(c)] = value
    return replace(frame, samples=tuple(samples))


def disturbances(name, start, frames):
    """Use measured history, then vary the return without a finger."""
    if name == MISS:
        begin = next(i for i, f in enumerate(frames) if f.scan == 140)
        last = replace(frames[begin - 1], scan=140)
        for label, changes in (
                ("One zero", {52: 0}),
                ("Two zeros", {52: 0, 57: 0}),
                ("Overshoot", {52: -128, 57: 64}),
                ("Larger overshoot", {52: -128, 57: 128})):
            yield label, frames[:begin] + [inject(start, last, changes)], slice(begin, begin + 1)
    elif name == SPLIT:
        changed, quiet = rebound(frames)
        yield "Late zero", changed, quiet
        for extra in ((), (62,), (62, 72)):
            changed = frames.copy()
            for i in range(quiet.start, quiet.stop):
                values = {67: -128, 77: -128}
                for channel in extra:
                    values[channel] = frames[i].samples[start.channels.index(channel)] + NOISE
                changed[i] = inject(start, frames[i], values)
            yield f"Partial pair, {len(extra)} extra", changed, quiet


def main():
    cases = list(recordings())
    results = {name: replay(start, frames) for name, start, frames, _ in cases}
    print(f"{len(cases)} starts, {sum(len(fs) for _, _, fs, _ in cases)} scans")
    for label in RULES:
        taps, gains, lost, outside = [], {}, 0, 0
        print(label)
        for name, _, frames, tap in cases:
            variants = results[name]
            result = variants[label]
            if tap:
                taps.append(score(result, tap, tap[1] + 24)[0])
            for f, peak, active in zip(frames, variants["Five"].peaks, result.screen, strict=True):
                if active and peak < THRESHOLD:
                    gains.setdefault(name, []).append(f.scan)
                    outside += not f.down
                lost += not active and peak >= THRESHOLD
            if name == MISS:
                print("  Retap:", result.peaks[slice(*tap)])
            if name == SPLIT:
                print(f"  Following hold: {sum(result.screen[-16:])}/16")
        print(f"  Clean retaps {sum(taps)}/{len(taps)}, gained {sum(map(len, gains.values()))}, "
              f"lost {lost}, outside reference {outside}")
        print(" ", gains)

    print("Simulated additional active scans on quiet references:", *RULES)
    for name, start, frames, _ in cases:
        for label, changed, span in disturbances(name, start, frames):
            simulated = replay(start, changed)
            print(f"  {label} ({len(changed[span])} scans):",
                  *(sum(r.screen[span]) for r in simulated.values()))


if __name__ == "__main__":
    main()
