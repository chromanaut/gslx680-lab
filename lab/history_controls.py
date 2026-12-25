"""Controls for the offline history comparison in experiment 142."""

from collections import Counter
from itertools import groupby

from lab import gentle_holds, lift_fades, slow_approach
from lab.baseline import starts
from lab.clear_history import RULES, replay
from lab.combined_recovery import disturbances, totals
from lab.coordinates import THRESHOLD
from lab.live_pairs import RETURN


def compare(rows):
    columns = {rule: replay(rows, rule) for rule in RULES}
    for group in zip(*columns.values(), strict=True):
        if len({o.report[1:] for o in group}) != 1:
            raise ValueError("changed Home or cancellation")
    return columns


def recordings():
    yield from slow_approach.previous()
    for name in ("gentle-center", "gentle-control", "slow-singles", "slow-pairs", "slow-idle"):
        for n, (_, frames) in enumerate(list(starts(name + "-a4lite"))[1::2], 1):
            yield f"{name}/{n}", frames


def changes():
    """Include all scans, even startup activity before the gesture cues."""
    for name, frames in recordings():
        columns = compare([f.samples for f in frames])
        for rule, outputs in columns.items():
            counts = Counter()
            for f, before, after in zip(frames, columns["Wait"], outputs, strict=True):
                if before == after:
                    continue
                counts["changed"] += 1
                a, b = len(before.report[0]), len(after.report[0])
                counts["added"] += max(0, b - a)
                counts["lost"] += max(0, a - b)
                counts["outside"] += b > a and not f.down
                counts["pulse"] += before.pulse != after.pulse
            if counts:
                yield name, rule, +counts


def disturbed():
    outside = Counter()
    pairs = Counter()

    def model(start, frames):
        if frames[0].scan != 17 or start.channels != tuple(range(141)):
            raise ValueError("expected a full-grid startup")
        columns = compare([f.samples for f in frames])
        for rule, outputs in columns.items():
            for f, before, after in zip(frames, columns["Wait"], outputs, strict=True):
                outside[rule] += not f.down and before.report != after.report
                pairs[rule] += len(after.report[0]) > 1
        return [[bool(o.report[0]) for o in col] for col in columns.values()]

    scores = totals(scores for _, scores in disturbances(model=model))
    for rule, score in zip(RULES, scores, strict=True):
        yield rule, score, outside[rule], pairs[rule]


def holds():
    for key, rows, peaks in gentle_holds.transfers():
        columns = compare(rows)
        scores = {rule: gentle_holds.score(peaks, outputs[RETURN:])
                  for rule, outputs in columns.items()}
        for rule, score in scores.items():
            if score != scores["Wait"]:
                yield key, rule, score


def fades(*, model=compare, rules=RULES):
    results = {rule: Counter() for rule in rules}
    for case in lift_fades.cases():
        reference = [max(row[:140]) >= THRESHOLD for row in case.reference]
        last = max(i for i, down in enumerate(reference) if down)
        for rule, outputs in model(case.rows).items():
            counts = results[rule]
            contacts = outputs[RETURN:]
            if any(o.report[1:] != (False, False) or len(o.report[0]) > 1 for o in contacts):
                raise ValueError("unexpected Home, cancellation or pair")
            down = [bool(o.report[0]) for o in contacts]
            for i, (hit, expected) in enumerate(zip(down, reference, strict=True)):
                if contacts[i].pulse != (hit or (i > 0 and down[i - 1])):
                    raise ValueError("incorrect release pulse")
                counts["outside"] += hit and not expected
                counts["lost"] += expected and not hit
            if contacts[-1].pulse:
                raise ValueError("activity at end of fade")
            counts["missed"] += not any(down)
            counts["split"] += sum(on for on, _ in groupby(down)) > 1
            counts["late"] += any(down[last + 1:])
    return results


def main():
    for change in changes():
        print("Recording", *change)
    for rule, score, outside, pairs in disturbed():
        print("Disturbances", rule, score, "changed outside", outside, "pairs", pairs)
    for change in holds():
        print("Attenuated", *change)
    for rule, counts in fades().items():
        print("Fades", rule, counts)


if __name__ == "__main__":
    main()
