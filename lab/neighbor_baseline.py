"""Experiment 150. Check a rising neighbor against the startup baseline too."""

import argparse
from collections import Counter
from functools import partial
from statistics import median

from lab import confirm_pairs, deferred_margin, margin_sweep, pair_shape, peak_support, slow_lifts
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD
from lab.peaks import NEIGHBORS
from lab.recorded_noise import PREFIX
from lab.retap_deficit import Correction, replay as original
from lab.retap_rises import peak_rises
from lab.retap_timing import rises


LIMITS = {"Positive": 1, "Raw24": 24, "Median24": 24}
RULES = ("Current", 18, *LIMITS)


def witness(rule, raw, shifts, delta, neighbors, minimum=24):
    """One unshifted cell must meet both tests on this scan."""
    background = median(raw[c] for c in range(140)) if rule == "Median24" else 0
    return any(not shifts[c] and delta[c] >= minimum and raw[c] - background >= LIMITS[rule]
               for c in neighbors)


def primary(rule, limit, raw, shifts, anchor):
    peak, delta = peak_rises(raw, shifts, anchor)
    return witness(rule, raw, shifts, delta, NEIGHBORS[peak], limit)


def recovered(rule, raw, shifts, anchor, levels):
    # Primary already passed inside Reference. Check any other corrected peaks.
    def accept(peak, delta):
        return witness(rule, raw, shifts, delta, NEIGHBORS[peak])

    return peak_support.choices(raw, shifts, anchor, levels, accept=accept)["Separate"]


def mixed(rule, raw, shifts, anchor):
    shape = pair_shape.measure(raw, shifts, anchor)
    if shape is None:
        return None
    # Exclude both neighborhoods of the visible finger, as in experiment 145.
    delta = rises(range(140), raw[:140], anchor)
    return shape if witness(rule, raw, shifts, delta, shape.candidate.support) else None


def replay(rows, rule):
    if rule not in LIMITS:
        return original(rows, rule)
    model = Correction(18)
    model.reference.neighbor_check = partial(primary, rule)
    scans = list(confirm_pairs.proposals(rows, model=model, measure=partial(mixed, rule),
                                         recovered=partial(recovered, rule)))
    outputs = list(slow_lifts.track(scans, partial(pair_shape.confirm, "Wide")))
    return model, scans, outputs


def columns(rows):
    return {rule: replay(rows, rule)[2] for rule in RULES}


def weak_tap():
    """Compare electrode 72 with both baselines on the original Lite round 2 retap."""
    start, frames = list(starts("grid-onsets-a4lite"))[3]
    rows = [f.samples for f in frames]
    model, _, immediate = replay(rows, 18)
    _, _, guarded = replay(rows, "Median24")
    for i, frame in enumerate(frames):
        if i < PREFIX or frame.peak < THRESHOLD:
            continue
        raw = frame.samples
        if model.shifts[i][72] or max(raw[:140]) >= THRESHOLD:
            raise ValueError("expected an unshifted neighbor and a corrected contact")
        yield (frame.scan, raw[72], raw[72] - median(raw[:140]), reference_values(start, frame)[72],
               bool(immediate[i].report[0]), bool(guarded[i].report[0]))


def windows(device):
    """Nonoverlapping full-grid idle windows with the recorded baseline intact."""
    for start, frames in list(starts("grid-onsets-idle-" + device))[1::2]:
        if start.channels != tuple(range(141)) or frames[0].scan != 17:
            raise ValueError("expected full-rate idle grid")
        for i in range(0, len(frames) - 20, 21):
            yield [f.samples for f in frames[i:i + 21]]


def inject(rows, neighbor, *, offset=()):
    """Pause on Home, optionally drop four cells for eight scans, then release."""
    if len(rows) != 21:
        raise ValueError("expected 21 scans")
    result = [list(row) for row in rows]
    result[0][140] += 300
    if neighbor:
        for row in result[1:9]:
            for c, depth in ((62, 280), (67, neighbor), (72, 96), (77, 64)):
                row[c] -= depth
    for row in result[9:]:
        for c in offset:
            row[c] += 24
    return list(map(tuple, result))


def false_scans(rows, rule):
    _, _, outputs = replay(rows, rule)
    for i, output in enumerate(outputs):
        points, home, cancel = output.report
        if home != (i == 0) or cancel or (points and i < 9):
            raise ValueError("unexpected activity outside the return test")
    return sum(bool(o.report[0]) for o in outputs[9:])


def summarize(counts):
    return Counter(trials=len(counts), any=sum(c > 0 for c in counts),
                   full=counts.count(12), scans=sum(counts))


def returns():
    for length in (5, 32):
        for neighbor in (116, 180):
            for rule in RULES:
                counts = [margin_sweep.negative(rule, depth, neighbor, length=length, run=replay)
                          for depth in range(180, 245)]
                print("Flat", length, neighbor, rule, dict(summarize(counts)))

    clear = [(0,) * 141] * 21
    for label, offset in (("Common", range(140)), ("Local", (72, 77))):
        rows = inject(clear, 144, offset=offset)
        print(label, {rule: false_scans(rows, rule) for rule in RULES})

    for device in ("a4", "a4lite"):
        idle = list(windows(device))
        for neighbor in (0, 144, 220):
            trials = [inject(rows, neighbor) for rows in idle]
            for rule in RULES:
                counts = [false_scans(rows, rule) for rows in trials]
                print(device, neighbor, rule, dict(summarize(counts)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--controls", action="store_true", help="originals, transfers, disturbances and fades")
    mode.add_argument("--quick", action="store_true", help="shortened retap gaps")
    mode.add_argument("--lifts", action="store_true", help="partial lifts and surviving IDs")
    args = parser.parse_args()
    if args.controls:
        for row in weak_tap():
            print("Lite 2 scan, raw, centered, untouched, immediate, guarded", *row)
        deferred_margin.controls(rules=RULES, run=replay, compare=columns)
    elif args.quick:
        scores = deferred_margin.quick(deferred_margin.quick_inputs(), rules=RULES, run=replay)
        for key, counts in scores.items():
            print("Quick", *key, dict(counts))
    elif args.lifts:
        margin_sweep.lifted_pairs(model_columns=columns, rules=RULES)
    else:
        returns()
