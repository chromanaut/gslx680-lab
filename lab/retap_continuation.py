"""Experiment 76. Separate onset and continuation of a provisional retap."""

from lab.baseline import starts
from lab.centered_retaps import interval
from lab.coordinates import NOISE, THRESHOLD
from lab.lift_rebound import rebound
from lab.lift_replay import Projection, score
from lab.peaks import NEIGHBORS
from lab.retap_confirm import disturbances, inject
from lab.retap_timing import candidates, delayed, onset, replay as timing, rises, stress, weakened
from lab.short_gap import MISS, SPLIT, model, recordings, replay as control


RULES = ("Sustained", "Onset only", "One", "Witness")


def continues(rule, pair, far, rise, relative, unshifted):
    """Keep the same peak and partner, with support relative to pre-contact."""
    c, partner = pair
    extra = [j for j in NEIGHBORS[c] if j != partner and rise.get(j, 0) >= NOISE // 2]
    if not extra:
        return False
    if far == 2 or rule == "Onset only":
        return True
    if far == 0 or rule == "Sustained":
        return False
    return rule == "One" or any(j in unshifted and relative[j] > NOISE for j in extra)


def replay(start, frames, ordinary=None):
    if ordinary is None:
        ordinary = control(start, frames)
    channels = start.channels[:start.width]
    provisional = model(start.channels, frames[0].scan - 1, allowance=NOISE)
    active = {rule: {} for rule in RULES}
    peaks = {rule: [] for rule in RULES}
    previous = None
    for f, base in zip(frames, ordinary.peaks, strict=True):
        raw = f.samples[:start.width]
        shifts = provisional.shift[:start.width]
        current = {rule: {} for rule in RULES}
        values = dict.fromkeys(RULES, base)
        if previous is not None:
            unshifted = {j for j, amount in zip(channels, shifts, strict=True) if not amount}
            for pair, peak, smaller, other, relative in candidates(channels, raw, previous, shifts):
                far = sum(abs(relative[j]) > NOISE for j in pair)
                for rule in RULES:
                    anchor = active[rule].get(pair)
                    if anchor is None:
                        if far != 2 or not onset("Sustained", smaller, other):
                            continue
                        anchor = previous
                    elif not continues(rule, pair, far, rises(channels, raw, anchor), relative, unshifted):
                        continue
                    current[rule][pair] = anchor
                    if base < THRESHOLD:
                        values[rule] = max(values[rule], peak)
        for rule in RULES:
            peaks[rule].append(values[rule])
        active = current
        previous = raw
        provisional.step(f.scan, f.samples)
    return {k: Projection(ordinary.state, ordinary.shifts, tuple(v), ordinary.home)
            for k, v in peaks.items()}


def cases():
    yield from recordings()
    for i, (start, frames) in enumerate(list(starts("centered-retaps-a4"))[1::2], 1):
        _, begin, end = interval(frames)
        yield f"centered {i}", start, frames, (begin, end)


def returning(start, frames):
    """Start with the simultaneous false onset from 71. Change it one scan later."""
    _, quiet = rebound(frames)
    together = delayed(start, frames, quiet, 0)
    for label, values in (("Peak to zero", {67: 0}),
                          ("Peak to zero, positive neighbor", {67: 0, 72: 96})):
        changed = together.copy()
        for i in range(quiet.start + 1, quiet.stop):
            changed[i] = inject(start, changed[i], values)
        yield label, changed, quiet


def after_lift(start, frames):
    """Keep trial four through the last tap scan. Vary only the quiet tail."""
    _, _, end = interval(frames)
    for label, values in (("Both to zero", {52: 0, 57: 0}),
                          ("One to zero", {52: 0, 57: -128}),
                          ("One to zero, positive neighbor", {52: 0, 57: -128, 62: 96})):
        changed = frames[:end] + [inject(start, f, values) for f in frames[end:]]
        yield label, changed, slice(end, None)


def main():
    trials = list(cases())
    results = {}
    for name, start, frames, _ in trials:
        ordinary = control(start, frames)
        reports = replay(start, frames, ordinary)
        if reports["Sustained"] != timing(start, frames, ordinary)["Sustained"]:
            raise ValueError(f"{name}: baseline differs from experiment 71")
        results[name] = ordinary, reports

    print(len(trials), "starts,", sum(len(fs) for _, _, fs, _ in trials), "scans")
    for rule in RULES:
        added, lost, outside, taps = {}, 0, 0, []
        for name, _, frames, tap in trials:
            ordinary, reports = results[name]
            result = reports[rule]
            if tap:
                taps.append(score(result, tap, tap[1] + 24)[0])
            for f, old, new in zip(frames, ordinary.screen, result.screen, strict=True):
                if new and not old:
                    added.setdefault(name, []).append(f.scan)
                    outside += not f.down
                lost += old and not new
            if name == SPLIT:
                hold = sum(result.screen[-16:])
            if name in ("centered 4", "centered 6", "centered 8"):
                print(rule, name, result.peaks[slice(*tap)])
        print(f"{rule}: {sum(taps)}/{len(taps)} clean, hold {hold}/16, "
              f"+{sum(map(len, added.values()))}/-{lost}, {outside} outside reference")
        print(added)

    print("Active scans or trials:", *RULES)
    for name, start, frames, tap in trials:
        for label, changed, span in disturbances(name, start, frames):
            print(label, *(sum(r.screen[span]) for r in replay(start, changed).values()))
        if name == SPLIT:
            for label, counts in stress(start, frames, project=replay):
                print(label, *counts)
            for label, changed, span in returning(start, frames):
                print(label, *(sum(r.screen[span]) for r in replay(start, changed).values()))
        if name == "centered 4":
            for label, changed, span in after_lift(start, frames):
                print(label, *(sum(r.screen[span]) for r in replay(start, changed).values()))
        if name == MISS:
            reports = replay(start, weakened(start, frames))
            print("Weakened retap", *(sum(r.screen[slice(*tap)]) for r in reports.values()))


if __name__ == "__main__":
    main()
