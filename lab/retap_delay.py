"""Experiment 80. Defer ambiguous provisional presses for one scan."""

from dataclasses import replace

from lab.coordinates import NOISE, THRESHOLD
from lab.lift_rebound import rebound
from lab.lift_replay import Projection, score
from lab.retap_confirm import inject
from lab.retap_continuation import after_lift, cases
from lab.retap_onset import CHECKS, overshoot, replay as immediate
from lab.retap_timing import candidates, onset, rises, support, weakened
from lab.short_gap import MISS, SPLIT, model, replay as control, wide_tap


RULES = ("Either", "Wait", "Selective", "Growth")


def replay(start, frames, ordinary=None):
    """Follow each ordered pair independently. Only the current scan can be published."""
    if ordinary is None:
        ordinary = control(start, frames)
    channels = start.channels[:start.width]
    provisional = model(start.channels, frames[0].scan - 1, allowance=NOISE)
    peaks = {rule: [] for rule in RULES}
    active = {}
    previous = None
    for frame, base in zip(frames, ordinary.peaks, strict=True):
        raw = frame.samples[:start.width]
        shifts = provisional.shift[:start.width]
        current = {}
        values = dict.fromkeys(RULES, base)
        if previous is not None:
            for pair, peak, smaller, other, relative in candidates(channels, raw, previous, shifts):
                if any(abs(relative[j]) <= NOISE for j in pair):
                    continue
                if pair not in active:
                    if not onset("Sustained", smaller, other):
                        continue
                    change = rises(channels, raw, previous)
                    large = max(change[j] for j in pair)
                    positive = any(relative[j] > NOISE for j in pair)
                    if not CHECKS["Either"](large, other[0], positive):
                        continue
                    anchor = previous
                    strong = 2 * other[0] >= large
                    ready = ("Either", "Selective", "Growth") if strong else ("Either",)
                    growth = True if strong else None
                else:
                    anchor, growth = active[pair]
                    extra = support(pair, rises(channels, raw, anchor))
                    if not extra or extra[0] < NOISE // 2:
                        continue
                    # Decide once on the very next scan. A failed pair cannot
                    # qualify later just by staying elevated.
                    if growth is None:
                        change = rises(channels, raw, previous)
                        growth = min(change[j] for j in pair) >= NOISE // 2
                    ready = RULES if growth else ("Either", "Wait", "Selective")
                current[pair] = anchor, growth
                if base < THRESHOLD:
                    for rule in ready:
                        values[rule] = max(values[rule], peak)
        for rule in RULES:
            peaks[rule].append(values[rule])
        active = current
        previous = raw
        provisional.step(frame.scan, frame.samples)
    return {k: Projection(ordinary.state, ordinary.shifts, tuple(v), ordinary.home)
            for k, v in peaks.items()}


def overshoots(start, frames):
    """Continue experiment 79's overshoot for a second scan, then restore quiet."""
    first = overshoot(start, frames, NOISE // 2)
    quiet, pulse = first[-2:]
    for label, second in (("One scan", quiet), ("Repeated", pulse),
                          ("Rising", inject(start, pulse, {52: -96, 57: 128}))):
        trial = first + [replace(second, scan=pulse.scan + 1), replace(quiet, scan=pulse.scan + 2)]
        yield label, trial, slice(-3, None)


def disturbance(start, frames, span, peak, extra, growth=0):
    """Raise 67 and 77 together, adding the same amount to neighbors 62 and 72."""
    trial = frames.copy()
    for i in range(span.start, span.stop):
        step = growth if i > span.start else 0
        values = {67: peak + step, 77: -128 + step}
        for c in (62, 72):
            values[c] = frames[i].samples[start.channels.index(c)] + extra
        trial[i] = inject(start, frames[i], values)
    return trial


def sweep(start, frames, peak, extra, length, growth=0):
    """Use identical start positions for both lengths, leaving one clear scan."""
    _, quiet = rebound(frames)
    counts = dict.fromkeys(RULES, 0)
    ordinary = 0
    for i in range(quiet.start, quiet.stop - 2):
        trial = disturbance(start, frames[:i + 3], slice(i, i + length), peak, extra, growth)
        base = control(start, trial)
        ordinary += any(base.screen[i:])
        for rule, result in replay(start, trial, base).items():
            counts[rule] += any(result.screen[i:])
    return ordinary, *counts.values()


def reduce_second(start, frames, amount):
    """Reduce just channel 52 on the second scan of the five-scan-gap tap."""
    begin, _ = wide_tap(frames)
    changed = frames.copy()
    second = frames[begin + 1]
    changed[begin + 1] = inject(start, second, {52: second.samples[start.channels.index(52)] - amount})
    return changed


def recorded(trials):
    results = {}
    for name, start, frames, _ in trials:
        base = control(start, frames)
        reports = replay(start, frames, base)
        if reports["Either"] != immediate(start, frames, base)["Either"]:
            raise ValueError(f"{name}: onset differs from experiment 79")
        results[name] = reports

    print(len(trials), "starts,", sum(len(fs) for _, _, fs, _ in trials), "scans")
    for rule in RULES:
        clean = missed = late = taps = 0
        delays = []
        changed = {}
        for name, _, frames, tap in trials:
            result = results[name][rule]
            screen = result.screen
            before = results[name]["Either"].screen
            if tap:
                taps += 1
                begin, end = tap
                clean += score(result, tap, end + 24)[0]
                missed += not any(screen[begin:end])
                late += any(screen[end:end + 24])
                if any(screen[begin:end]):
                    delay = screen.index(True, begin, end) - before.index(True, begin, end)
                    if delay:
                        delays.append((name, delay))
            for f, old, new in zip(frames, before, screen, strict=True):
                if new and not old:
                    raise ValueError(f"{name}: added activity at {f.scan}")
                if old and not new:
                    changed.setdefault(name, []).append(f.scan)
        print(f"{rule}: {clean}/{taps} clean, {missed} missed, {late} with activity after lift")
        print("Retap delays in scans relative to Either:", delays)
        print("Scans omitted relative to Either:", changed)


def main():
    trials = list(cases())
    recorded(trials)
    print("Active scans:", *RULES)
    for name, start, frames, tap in trials:
        if name == MISS:
            for label, trial, span in overshoots(start, frames):
                print(label, *(sum(r.screen[span]) for r in replay(start, trial).values()))
            for amount in (0, 13, 14):
                trial = reduce_second(start, frames, amount)
                print("Second scan minus", amount,
                      *(sum(r.screen[slice(*tap)]) for r in replay(start, trial).values()))
            weak = replay(start, weakened(start, frames))
            print("Weakened first scan", *(sum(r.screen[slice(*tap)]) for r in weak.values()))
        if name == "centered 4":
            for label, trial, span in after_lift(start, frames):
                print(label, *(sum(r.screen[span]) for r in replay(start, trial).values()))

    _, start, frames, _ = next(t for t in trials if t[0] == SPLIT)
    _, quiet = rebound(frames)
    print("67, neighbor increase, length, growth, Five,", *RULES)
    for peak, extra in ((-128, 128), (-128, 160), (-256, 96), (-256, 208)):
        for length, growth in ((1, 0), (2, 0), (2, 32)):
            counts = sweep(start, frames, peak, extra, length, growth)
            print(peak, extra, length, growth, *counts, "trials with reports")
        trial = disturbance(start, frames, quiet, peak, extra)
        base = control(start, trial)
        results = (base, *replay(start, trial, base).values())
        print(peak, extra, "sustained", *(sum(r.screen[quiet]) for r in results), "active scans")


if __name__ == "__main__":
    main()
