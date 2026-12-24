"""Experiment 144. Replay earlier gestures and lifts with one-scan confirmation."""

from lab import clear_history, confirm_pairs, mixed_traces, pair_controls
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.live_pairs import RETURN


def live(*, model=confirm_pairs.compare):
    """Time the first pair and check adjacent IDs against untouched calibration."""
    for name in ("secondary-pairs", "slow-pairs"):
        runs = list(starts(name + "-a4lite"))[1::2]
        for n, (start, frames) in enumerate(runs, 1):
            rows = [f.samples for f in frames]
            body = [reference_values(start, f) for f in frames[RETURN:]]
            base = clear_history.replay(rows, "Grow4")
            for rule, outputs in model(rows):
                counts = mixed_traces.score(body, rows, outputs, offset=RETURN)
                counts["added"] = sum(len(b.report[0]) > len(a.report[0])
                                      for a, b in zip(base[RETURN:], outputs[RETURN:], strict=True))
                if counts["added split"] or counts["cancels"] or outputs[-1].pulse:
                    raise ValueError("unexpected pair, cancellation or missing release")
                yield name, n, rule, counts


def close_hold(*, model=confirm_pairs.compare):
    """Reproduce the weak start of the masked right finger in experiment 132."""
    name = "local-touch/548"
    rows = next(rows for key, rows in mixed_traces.traces() if key == name)
    data = mixed_traces.masked(rows, (63, 67, 73, 77))
    outputs = dict(model(data))
    for i, (_, _, args) in enumerate(confirm_pairs.proposals(data)):
        if i >= mixed_traces.PREFIX:
            level = args[0].level if args else None
            paired = {key for key, col in outputs.items() if len(col[i].report[0]) == 2}
            yield 548 + i - mixed_traces.PREFIX, level, paired


def main(model=confirm_pairs.compare, rules=confirm_pairs.RULES):
    for i, level, paired in close_hold(model=model):
        if i <= 553:
            print("local-touch", i, level, sorted(paired))
    for name, n, rule, counts in live(model=model):
        if counts["reference"]:
            print(name, n, rule, dict(+counts))
    for change in pair_controls.recorded(model=model):
        print("Added", *change)
    for check in (pair_controls.masks, pair_controls.subsets, pair_controls.lifts):
        options = {"rules": rules} if check == pair_controls.subsets else {}
        for key, counts in check(model=model, **options).items():
            print(check.__name__, key, dict(+counts))


if __name__ == "__main__":
    main()
