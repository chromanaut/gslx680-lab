"""Experiment 197. Replay whole marked A4 tap grids after weak swipe tails."""

import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from lab import swipe_holdout
from lab.confirmed_retry import Confirmed
from lab.coordinates import GRID, NOISE, PITCH, centroid
from lab.distant_probe import grid
from lab.margin_probe import predictions
from lab.paths import EXAMPLES
from lab.peaks import NEIGHBORS
from lab.swipe_continuation import distance
from lab.swipe_delivery import RISE, boundary
from lab.swipe_return import Rule


def weight(row):
    """Use the same 3x3 weights as the controller centroid around each scan's peak."""
    peak = max(range(140), key=row.__getitem__)
    return sum(max(0, row[i] - NOISE) for i in (peak, *NEIGHBORS[peak]))


WEIGHT_RISE = 2 * NOISE


class Weighted(Rule):
    def accept(self, step, previous, current):
        return (super().accept(step, previous, current)
                and weight(current) - weight(previous) <= WEIGHT_RISE)


WEIGHTED = Weighted("weight", check=True, rise=RISE.rise)


def recordings(path, log=print):
    """Check the new physical gestures before cutting them into replay inputs."""
    taps, landings = [], []
    for cue, before, motion, frames in swipe_holdout.windows(path, "retry-weak"):
        stroke, tap = swipe_holdout.runs(before)
        rows = [f.samples for f in frames]
        for rule in (RISE, WEIGHTED):
            after = rule.replay(rows, before)
            if after != motion or any((a.report, a.pulse) != (b.report, b.pulse)
                                      for a, b in zip(after, before, strict=True)):
                raise ValueError("changed swipe or tap")
            if boundary(after, tap.first) != "separate":
                raise ValueError("missing lift before recorded tap")
        taps.append(rows[tap.first:tap.last + 1])
        landings.append([rows[stroke.first]])
        log(cue, "gap", tap.first - stroke.last - 1, "peak", frames[tap.first].screen_peak,
            "weight", weight(rows[tap.first]))
    return taps, landings


def controls(*, rules=(RISE, WEIGHTED)):
    """Compare aligned reports and pulses against Motion on earlier recordings."""
    for device, mode in (("grid-a4", "retry-swipes"), ("paced-a4lite", "retry-paced"),
                         ("right-a4lite", "retry-right"), ("holdout-a4lite", "retry-holdout"),
                         ("delivery-a4lite", "retry-delivery")):
        path = EXAMPLES / f"swipe-{device}.log.gz"
        for _, before, motion, frames in swipe_holdout.windows(path, mode):
            rows = [f.samples for f in frames]
            for rule in rules:
                if rule.replay(rows, before) != motion:
                    raise ValueError(f"{rule.name} changed {device} replay")
            yield device


def align(tap, point):
    """Translate whole rows by integer pitches, keeping sub-electrode placement."""
    def shift(origin, target):
        # Round to the nearest pitch, with half a pitch going toward the positive side.
        return (target - origin + PITCH // 2) // PITCH

    x, y = centroid(tap[0], max(range(140), key=tap[0].__getitem__))
    dx, dy = shift(x, point[0]), shift(y, point[1])
    result = []
    for row in tap:
        screen = [0] * 140
        for i, channel in enumerate(GRID):
            r, c = divmod(i, 10)
            r, c = r + dy, c + dx
            if 0 <= r < 14 and 0 <= c < 10:
                screen[GRID[10 * r + c]] = row[channel]
            elif row[channel] > NOISE:
                raise ValueError("clipped tap signal")
        result.append(tuple(screen) + tuple(row[140:]))
    return result


def tails():
    """All weak extensions after the last ordinary scan of the 12 marked A4 swipes."""
    for n, (_, before, motion, frames) in enumerate(
            swipe_holdout.windows(EXAMPLES / "swipe-grid-a4.log.gz", "retry-swipes"), 1):
        rows = [f.samples for f in frames]
        runs = list(swipe_holdout.runs(before))
        first, last = runs[0].first, runs[-1].last
        for i in range(last + 1, len(rows)):
            if not motion[i].bridged:
                break
            # Omit leading idle only if replay still reproduces the whole stroke.
            prefix = rows[first:i + 1]
            if list(predictions(prefix, model=Confirmed())) != before[first:i + 1]:
                raise ValueError("changed swipe history")
            yield n, i - last, prefix, motion[i].report[0][0][1]


@dataclass(frozen=True)
class Return:
    stroke: int
    gap: int
    number: int
    step: int
    previous: tuple
    tap: list
    outcomes: dict


def returns(taps, *, translate, rules=(RISE, WEIGHTED)):
    """Replace the rest of a stroke after each weak scan. Never sum two baselines."""
    for stroke, gap, prefix, point in tails():
        start = len(prefix)
        for number, tap in enumerate(taps, 1):
            if translate:
                tap = align(tap, point)
            rows = prefix + tap + [grid()] * 2
            before = list(predictions(rows, model=Confirmed()))
            if before[start - 1].report[0] or not before[start].report[0]:
                raise ValueError(f"expected tap after clear on stroke {stroke}, gap {gap}")
            step = distance(point, before[start].report[0][0][1])
            if translate and step > PITCH // 2:
                raise ValueError("misaligned return")
            outcomes = {}
            for rule in rules:
                after = rule.replay(rows, before)
                if after[start].report != before[start].report or not after[start].pulse:
                    raise ValueError("changed tap onset")
                outcomes[rule.name] = boundary(after, start)
            yield Return(stroke, gap, number, step, prefix[-1], tap, outcomes)


def challenge(taps, *, translate):
    counts = Counter()
    for case in returns(taps, translate=translate):
        counts["cases"] += 1
        counts["near"] += case.step <= PITCH
        for name, result in case.outcomes.items():
            counts[name, result] += 1
            if result == "joined":
                counts[name, "source", case.number] += 1
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?", default=EXAMPLES / "swipe-weak-a4.log.gz")
    taps, landings = recordings(parser.parse_args().log)
    print("unchanged controls", dict(Counter(controls())))
    for label, inputs, translate in (("original", taps, False), ("aligned", taps, True),
                                     ("single scan", landings, True)):
        counts = challenge(inputs, translate=translate)
        print(label, counts["cases"], "within one pitch", counts["near"])
        for rule in (RISE, WEIGHTED):
            print(" ", rule.name, "joined", counts[rule.name, "joined"], "by source",
                  [counts[rule.name, "source", i] for i in range(1, len(inputs) + 1)])


if __name__ == "__main__":
    main()
