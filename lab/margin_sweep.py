"""Experiment 148. How much lift margin can the interrupted starts retain?"""

import argparse
from collections import Counter
from itertools import groupby

from lab import combined_recovery, history_controls, lift_replay, pair_controls, recorded_noise
from lab.coordinates import NOISE, THRESHOLD
from lab.distant_probe import grid
from lab.recorded_noise import PREFIX
from lab.recovery import Recovery
from lab.retap_deficit import matched, replay, transfers, upper


RULES = ("Current", 18, "Both")


def columns(rows):
    return {rule: replay(rows, rule)[2] for rule in RULES}


def disturbed(*, model_columns=columns, rules=RULES):
    """Repeat the 90 pre-tap and post-tap disturbances, including Home."""
    pairs = Counter()

    def model(start, frames):
        if frames[0].scan != 17 or start.channels != tuple(range(141)):
            raise ValueError("expected full-grid inputs")
        outputs = model_columns([f.samples for f in frames])
        for rule, col in outputs.items():
            pairs[rule] += sum(len(o.report[0]) > 1 for o in col)
            if any(a.report[1:] != b.report[1:] for a, b in zip(outputs["Current"], col, strict=True)):
                raise ValueError("Home or cancellation changed")
        return [[bool(o.report[0]) for o in col] for col in outputs.values()]

    trials = combined_recovery.disturbances(model=model)
    scores = combined_recovery.totals(scores for _, scores in trials)
    for rule, score in zip(rules, scores, strict=True):
        yield rule, score, pairs[rule]


def lifted_pairs(*, model_columns=columns, rules=RULES):
    """Seed both IDs before a partial lift, then test both measured lift orders."""
    def pairs(rows):
        return model_columns(rows).items()

    for rule, counts in pair_controls.subsets(model=pairs, rules=rules).items():
        print("Partial", rule, dict(counts))
    for key, counts in pair_controls.lifts(model=pairs).items():
        print("Lift", *key, dict(counts))


def controls():
    for device in ("a4", "a4lite"):
        for trial in matched(device, rules=RULES):
            print(device, *trial)
    totals, missed = transfers(recorded_noise.cases(), rules=RULES)
    for key, runs in missed.items():
        print("Miss", *key, *(run.hits for run in runs.values()))
    for key, counts in totals.items():
        print(*key, dict(counts))
    for rule, score, pairs in disturbed():
        print("Disturbed", rule, score, "pairs", pairs)
    for rule, counts in history_controls.fades(model=columns, rules=RULES).items():
        print("Fades", rule, dict(counts))


# These three transfers exposed a single-finger gain, the shortest
# recovered A4 pair and the Lite continuation loss in experiment 147.
TARGETS = (("a4", 3, "return/3", False), ("a4", 7, "return/3", True),
           ("a4lite", 3, "return/5", True))


def targets():
    for case in recorded_noise.cases():
        if case[:4] in TARGETS:
            yield case


def detected(case, margin):
    """Stop just after the last reference sample. Keep the whole startup."""
    last = max(i for i, down in enumerate(case.expected) if down)
    _, _, outputs = replay(case.rows[:PREFIX + last + 2], margin)
    return tuple(i for i in range(last + 1) if case.expected[i] and upper(outputs[PREFIX + i]))


def boundaries():
    for case in targets():
        results = ((m, detected(case, m)) for m in range(NOISE + 1))
        for hits, group in groupby(results, key=lambda item: item[1]):
            margins = [m for m, _ in group]
            yield case[:4], margins[0], margins[-1], hits


def historical():
    """Vary the old unpaused eight-scan margin on experiment 27 trial 2."""
    _, frames, last = next(t for t in lift_replay.trials(["held-touch"]) if t[0] == "held-touch 2")
    (start, end), stop = lift_replay.intervals(frames, last)
    result = lift_replay.project_with(frames, Recovery(20), 20)
    if not frames[0].scan <= result.state < frames[start - 1].scan:
        raise ValueError("missing historical lift decision")
    # Single decision, no subsequent joins. Adjust only shifted channels
    # after the decision, leaving all earlier samples unchanged.
    for margin in range(NOISE + 1):
        shifts = [v + NOISE - margin if v else 0 for v in result.shifts]
        peaks = [max(v + s for v, s in zip(f.samples, shifts, strict=True))
                 if f.scan > result.state else max(f.samples) for f in frames[:stop]]
        yield margin, peaks[start - 1], max(peaks[:start]), max(peaks[end:])


def negative(rule, depth, neighbor, *, length=5, support=True, run=replay):
    """A brief Home press, a local negative step and 12 unchanged clear scans."""
    row = list(grid())
    row[62], row[67] = -depth, -neighbor
    if support:
        row[72], row[77] = -NOISE, -NOISE // 2
    rows = [grid(contact=(140,))] + [tuple(row)] * length + [grid()] * 12
    _, _, outputs = run(rows, rule)
    if any(o.report[0] for o in outputs[:-12]):
        raise ValueError("unexpected activity before the negative step ended")
    return sum(bool(o.report[0]) for o in outputs[-12:])


def rebounds():
    for neighbor in (116, 180):
        for rule in ("Current", "Neighbor", 18, "Both"):
            for length, support in ((4, True), (5, False), (5, True)):
                failures = []
                for depth in range(THRESHOLD, THRESHOLD + NOISE + 1):
                    count = negative(rule, depth, neighbor, length=length, support=support)
                    if count:
                        failures.append((depth, count))
                yield neighbor, rule, length, support, failures


def sweep():
    for name, low, high, hits in boundaries():
        print(*name, low, high, "hits", hits)
    for margin, before, early, late in historical():
        if margin in (0, 18, 52, 53, 64):
            print("Historical", margin, "preceding", before, "early max", early, "late max", late)
    for neighbor, rule, length, support, failures in rebounds():
        print("Drop", neighbor, rule, length, support, "failures", len(failures),
              "first and last", failures[:1], failures[-1:])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--controls", action="store_true", help="replay measured starts, disturbances and fades")
    mode.add_argument("--lifts", action="store_true", help="check partial lifts and surviving IDs")
    args = parser.parse_args()
    if args.controls:
        controls()
    elif args.lifts:
        lifted_pairs()
    else:
        sweep()
