"""Experiment 143. Check recovered pairs, single fingers and staggered lifts."""

from collections import Counter

from lab import bank_replay, clear_history, false_pairs, mixed_traces, pair_continuity, slow_approach
from lab.coordinates import GRID, NOISE
from lab.history_controls import recordings


def recorded(*, model=false_pairs.compare):
    """Count additions to Grow4 across all recorded starts."""
    for name, frames in recordings():
        rows = [f.samples for f in frames]
        base = clear_history.replay(rows, "Grow4")
        for rule, outputs in model(rows):
            added = [i for i, (a, b) in enumerate(zip(base, outputs, strict=True))
                     if len(b.report[0]) > len(a.report[0])]
            if added:
                yield name, rule, len(added)


def masks(*, model=false_pairs.compare):
    """Include the one-finger controls and raw splits from experiment 132."""
    totals = {}
    for _, mask, rows, data in mixed_traces.inputs():
        for rule, outputs in model(data):
            scores = mixed_traces.score(rows, data, outputs)
            totals.setdefault(("profile" if mask == "full" else "flat", rule), Counter()).update(scores)
    return totals


def lifts(*, model=false_pairs.compare):
    """Disturb the departing side in both lift orders on measured startups."""
    totals = {}
    for _, _, left, i, data in bank_replay.lifts():
        clean = dict(model(data))
        shifts = next(step[2] for j, step in enumerate(slow_approach.steps(data, "Wait")) if j == i)
        cells = [c for c in GRID if (c in bank_replay.LEFT) == left and shifts[c]]
        side = "left" if left else "right"
        ids = {}
        for rule, col in clean.items():
            counts = totals.setdefault((side, rule), Counter())
            pair = sorted(col[i - 1].report[0], key=lambda item: item[1][0])
            if len(pair) != 2:
                counts["no pair"] += 1
                continue
            counts["confirmed"] += 1
            ids[rule] = pair[1 if left else 0][0]
            if not cells or any(len(o.report[0]) != 1 for o in col[i:i + 4]):
                raise ValueError("expected one survivor over corrected cells")
        for level in (-NOISE // 4, 0, NOISE // 4):
            changed = data.copy()
            for j in range(i, i + 3):
                changed[j] = tuple(level if c in cells else v for c, v in enumerate(data[j]))
            for rule, col in model(changed):
                if rule not in ids:
                    continue
                counts = totals[side, rule]
                counts["challenges"] += 1
                counts["extended"] += any(len(o.report[0]) == 2 for o in col[i:i + 3])
                counts["lost ID"] += any(ids[rule] not in dict(o.report[0]) for o in col[i:i + 4])
                if col[-1].pulse or any(a.pulse != b.pulse for a, b in zip(clean[rule], col, strict=True)):
                    raise ValueError("release changed after lift disturbance")
    return totals


def subsets(*, model=false_pairs.compare, rules=false_pairs.RULES):
    """Replay every subset of the six shifted electrodes from experiment 134."""
    totals = {rule: Counter() for rule in rules}
    for _, _, data in pair_continuity.lifts():
        # Show the original pair once before masking. Otherwise the history
        # rules never see two fingers and cannot be tested for late release.
        i = mixed_traces.PREFIX
        original = tuple(v - shift for v, shift in zip(data[i], data[i - 1], strict=True))
        rows = data[:i] + [original] + data[i:]
        for rule, col in model(rows):
            pair, *disturbed, single, release, quiet = col[i + 1:]
            counts = totals[rule]
            if len(pair.report[0]) != 2:
                raise ValueError("expected a confirmed pair before the lift")
            counts["confirmed"] += 1
            survivor, = single.report[0]
            counts["extended"] += any(len(o.report[0]) == 2 for o in disturbed)
            counts["lost ID"] += any(survivor not in o.report[0] for o in [pair, *disturbed])
            if release.report[0] or not release.pulse or quiet.pulse:
                raise ValueError("release changed after partial lift")
    return totals


def main():
    for change in recorded():
        print("Recovered", *change)
    for check in (masks, subsets, lifts):
        for key, counts in check().items():
            print(check.__name__, key, counts)


if __name__ == "__main__":
    main()
