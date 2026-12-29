"""Experiment 188. Compare expiry with a one-scan buffer at the end of a weak stroke."""

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from itertools import chain

from lab import swipe_holdout as holdout
from lab.confirmed_retry import Confirmed
from lab.coordinates import NOISE, PITCH, THRESHOLD
from lab.distant_probe import grid
from lab.margin_probe import predictions
from lab.paths import EXAMPLES
from lab.swipe_continuation import distance, project


@dataclass(frozen=True)
class Rule:
    name: str
    limit: int | None = None
    check: bool = False
    rise: int | None = None
    direction: Callable | None = None

    def accept(self, step, previous, current):
        return self.accept_peak(step, max(current[:140]) - max(previous[:140]))

    def accept_peak(self, step, increase):
        return step <= PITCH and (self.rise is None or increase <= self.rise)

    def replay(self, rows, before):
        """Align by input scan for comparisons. The delayed stream starts with silence."""
        if self.check:
            if before[-1].pulse:
                raise ValueError("missing quiet tail")
            # Clock out the last pending report, then remove the initial empty slot.
            rows = chain(rows, [grid()])
            before = chain(before, [before[-1]])
        stream = project(rows, before, "Motion", limit=self.limit,
                         accept=self.accept if self.check else None, direction=self.direction)
        if self.check and next(stream).pulse:
            raise ValueError("missing initial quiet slot")
        output = list(stream)
        if output[-1].pulse:
            raise ValueError("output has no quiet tail")
        return output


RULES = (
    Rule("Motion"),
    *(Rule(f"cap-{n}", limit=n) for n in (1, 2, 4, 6, 8)),
    Rule("distance", check=True),
    *(Rule(f"rise-{n}", check=True, rise=n) for n in (NOISE, THRESHOLD // 2, NOISE * 2, THRESHOLD)),
)


def recorded():
    """Measure each marked A4 gap, then check the separate Lite recordings."""
    totals = {r.name: Counter() for r in RULES}
    levels = []
    for device, mode in (("grid-a4", "retry-swipes"), ("paced-a4lite", "retry-paced"),
                         ("right-a4lite", "retry-right"), ("holdout-a4lite", "retry-holdout")):
        path = EXAMPLES / f"swipe-{device}.log.gz"
        for n, (_, before, motion, frames) in enumerate(holdout.windows(path, mode), 1):
            rows = [f.samples for f in frames]
            if mode == "retry-paced" and n >= 9:
                tap = list(holdout.runs(before))[-1].first
                levels.append(frames[tap].screen_peak)
            for rule in RULES:
                after = rule.replay(rows, before)
                if rule.name == "Motion" and after != motion:
                    raise ValueError("window did not start with clear history")
                _, new, gaps, later = holdout.compare(before, after)
                counts = totals[rule.name]
                if mode == "retry-swipes":
                    counts.update(split=int(len(new) > 1), missing=sum(b for _, b in gaps), tails=later)
                    counts["longest"] = max(counts["longest"], later)
                else:
                    counts["lite"] += 1
                    counts["changed"] += after != motion
                    if mode == "retry-paced":
                        if n == 6:  # Possible bounce. Keep separate from the marked A4 gaps.
                            counts["bounce"] = len(new)
                        elif n >= 9:
                            counts["retaps"] += len(new) == 2
    return totals, levels


def injected(levels):
    """Replay both tap locations. Also vary just the first peak on merged near returns."""
    totals = {r.name: Counter() for r in RULES}
    for _, gap, label, rows, start, previous in holdout.tap_inputs():
        before = list(predictions(rows, model=Confirmed()))
        if before[start - 1].report[0] or not before[start].report[0]:
            raise ValueError("expected a clear scan before the synthetic tap")
        outputs = {r.name: r.replay(rows, before) for r in RULES}
        baseline_joined = bool(outputs["Motion"][start - 1].report[0])
        for rule in RULES:
            after = outputs[rule.name]
            if after[start].report != before[start].report or not after[start].pulse:
                raise ValueError("lost tap onset")
            joined = bool(after[start - 1].report[0])
            counts = totals[rule.name]
            counts[label] += joined
            if not joined and not any(not o.report[0] and o.pulse for o in after[start - gap:start]):
                raise ValueError("no release pulse before the tap")
            if label == "near" and rule.check and baseline_joined:
                # Sensitivity only. Hold the geometry fixed and test the
                # return predicate at each measured first-tap amplitude.
                step = distance(previous, before[start].report[0][0][1])
                for level in levels:
                    counts[level] += rule.accept_peak(step, level - max(rows[start - 1][:140]))
    return totals


def main():
    live, levels = recorded()
    taps = injected(levels)
    print("rule split missing tails longest lite-changes retaps bounce-runs near corner", *levels)
    for rule in RULES:
        c, t = live[rule.name], taps[rule.name]
        print(rule.name, c["split"], c["missing"], c["tails"], c["longest"], c["changed"],
              c["retaps"], c["bounce"], t["near"], t["corner"],
              *(t[level] if rule.check else "-" for level in levels))


if __name__ == "__main__":
    main()
