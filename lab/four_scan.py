"""Experiment 81. Test a provisional return immediately after four stable scans."""

from dataclasses import replace
from statistics import median

from lab.centered_retaps import interval, shorten
from lab.coordinates import NOISE, THRESHOLD
from lab.lift_rebound import rebound
from lab.lift_replay import Projection, score
from lab.peaks import NEIGHBORS
from lab.retap_confirm import inject
from lab.retap_continuation import after_lift, cases
from lab.retap_delay import disturbance, overshoots
from lab.retap_timing import candidates, onset, rises
from lab.short_gap import MISS, SPLIT, model, replay as control


RULES = ("Both", "One", "Two", "Strong")


def proposal(start, frames):
    """Freeze the first four-scan decision before its follow-up or the returning touch."""
    early = model(start.channels, frames[0].scan - 1, stable=4)
    for i, frame in enumerate(frames):
        early.step(frame.scan, frame.samples)
        if early.state:
            if early.state == frame.scan and sum(map(bool, early.shift[:start.width])) >= 2:
                return i, tuple(early.shift[:start.width])
            break
    return None


def evidence(channels, shifts, anchor, raw):
    """Recheck each pair and its unshifted neighbors against the last clear sample."""
    change = rises(channels, raw, anchor)
    for pair, peak, smaller, other, relative in candidates(channels, raw, anchor, shifts):
        if not onset("Sustained", smaller, other):
            continue
        far = sum(abs(relative[c]) > NOISE for c in pair)
        if far == 2:
            yield "Both", pair, peak
        if not far:
            continue
        neighbors = NEIGHBORS[pair[0]]
        levels = sorted((relative[c] for c, shift in zip(channels, shifts, strict=True)
                         if not shift and c in neighbors and change[c] >= NOISE), reverse=True)
        if levels and levels[0] > NOISE:
            yield "One", pair, peak
            if len(levels) >= 2 and levels[1] > NOISE // 2:
                yield "Two", pair, peak
                if levels[1] > NOISE:
                    yield "Strong", pair, peak


def replay(start, frames):
    ordinary = control(start, frames)
    reports = {"Five": ordinary, "Four": control(start, frames, stable=4)}
    peaks = {rule: list(ordinary.peaks) for rule in RULES}
    decision = proposal(start, frames)
    if decision:
        i, shifts = decision
        channels = start.channels[:start.width]
        anchor = frames[i].samples[:start.width]
        active = None
        for j in range(i + 1, len(frames)):
            raw = frames[j].samples[:start.width]
            current = set()
            for rule, pair, peak in evidence(channels, shifts, anchor, raw):
                if active is not None and (rule, pair) not in active:
                    continue
                current.add((rule, pair))
                if ordinary.peaks[j] < THRESHOLD:
                    peaks[rule][j] = max(peaks[rule][j], peak)
            if not current:
                break
            active = current
    for rule, values in peaks.items():
        reports[rule] = Projection(ordinary.state, ordinary.shifts, tuple(values), ordinary.home)
    return reports


def replace_tap(start, frames, peak, extra, length):
    """Translate a prior disturbance to the onset window using only the last clear sample."""
    _, begin, end = interval(frames)
    quiet = frames[begin - 1]
    values = {52: peak, 57: -128}
    for c in (62, 67):
        values[c] = quiet.samples[start.channels.index(c)] + extra
    pulse = inject(start, quiet, values)
    trial = frames[:begin]
    for j in range(begin, end + 1):
        source = pulse if j < begin + length else quiet
        trial.append(replace(source, scan=frames[j].scan))
    return trial, slice(begin, end + 1)


def trace(start, frames):
    gap, begin, end = interval(frames)
    i, shifts = proposal(start, frames)
    channels = start.channels[:start.width]
    print("Trial 8, proposed after", frames[i].scan,
          {c: d for c, d in zip(channels, shifts, strict=True) if d})
    print("Scan, reference, controller, 52, 57, 62, 67")
    for f in frames[begin - gap:end]:
        print(f.scan, f.peak, f.screen_peak, *(f.samples[channels.index(c)] for c in (52, 57, 62, 67)))
    first = frames[begin].samples[:start.width]
    background = median(v for v, d in zip(first, shifts, strict=True) if not d)
    print("Onset background", background)
    for amount in (0, 4, 5):
        trial = frames.copy()
        trial[begin] = inject(start, frames[begin], {52: first[channels.index(52)] + amount})
        result = replay(start, trial)["Two"]
        print("Added to 52 at onset", amount, "Two peaks", result.peaks[begin:end])


def recorded(trials):
    results = {name: replay(start, frames) for name, start, frames, _ in trials}
    print(len(trials), "starts,", sum(len(fs) for _, _, fs, _ in trials), "scans")
    for rule in ("Five", "Four", *RULES):
        gained, lost, outside, missed = 0, 0, 0, 0
        clean = []
        for name, _, frames, tap in trials:
            base, result = results[name]["Five"], results[name][rule]
            if tap:
                clean.append(score(result, tap, tap[1] + 24)[0])
                missed += not any(result.screen[slice(*tap)])
            for f, before, after in zip(frames, base.screen, result.screen, strict=True):
                gained += after and not before
                lost += before and not after
                outside += after and not before and not f.down
        print(f"{rule}: {sum(clean)}/{len(clean)} clean, {missed} missed, "
              f"+{gained}/-{lost}, {outside} outside reference")


def controls(trials):
    """Score shortened gestures and injections separately from the original recordings."""
    for name, start, frames, tap in trials:
        if name.startswith(("centered ", "follow-touch-a4 ")):
            short = frames[:tap[1] + 24]
            gap, _, _ = interval(short)
            if gap > 4 and gap % 2 == 0:
                trial, begin, end = shorten(short, gap - 4)
                yield f"{name} shortened to four", start, trial, slice(begin, end)
        if name == MISS:
            for label, trial, span in overshoots(start, frames):
                yield f"Overshoot {label}", start, trial, span
        if name == SPLIT:
            _, quiet = rebound(frames)
            for peak, extra in ((-128, 160), (-256, 208)):
                trial = disturbance(start, frames, quiet, peak, extra)
                yield f"Late disturbance {extra}", start, trial, quiet
        if name == "centered 4":
            for label, trial, span in after_lift(start, frames):
                yield label, start, trial, span
        if name == "centered 8":
            for peak, extra in ((-128, 64), (-128, 142), (-128, 143), (-128, 160), (-256, 208)):
                for length in (1, 4):
                    trial, span = replace_tap(start, frames, peak, extra, length)
                    yield f"Immediate {peak}, +{extra}, length {length}", start, trial, span


def main():
    trials = list(cases())
    _, start, frames, _ = next(t for t in trials if t[0] == "centered 8")
    trace(start, frames)
    recorded(trials)
    print("Active scans: Five Four", *RULES)
    for label, start, trial, span in controls(trials):
        print(label, *(sum(r.screen[span]) for r in replay(start, trial).values()))


if __name__ == "__main__":
    main()
