"""Experiment 199. Check the incoming direction before joining a weak swipe to a tap."""

from collections import Counter
from dataclasses import replace
from itertools import product

from lab import swipe_holdout, swipe_tap_onsets, swipe_weak
from lab.coordinates import PITCH
from lab.paths import EXAMPLES
from lab.swipe_continuation import distance
from lab.swipe_weak import WEIGHTED


def products(previous, weak, current):
    """Dot and absolute cross product of the steps into and out of the weak point."""
    a, b = weak[0] - previous[0], weak[1] - previous[1]
    c, d = current[0] - weak[0], current[1] - weak[1]
    return a * c + b * d, abs(a * d - b * c)


def forward(previous, weak, current):
    dot, cross = products(previous, weak, current)
    # A stationary step has no heading. Fall back to the signal checks.
    return dot > 0 or (dot == 0 and cross == 0)


def cone(previous, weak, current):
    dot, cross = products(previous, weak, current)
    return dot >= cross


def guarded(previous, weak, current):
    if min(distance(previous, weak), distance(weak, current)) < PITCH // 4:
        return True
    return cone(previous, weak, current)


DIRECTIONS = (forward, cone, guarded)
RULES = (WEIGHTED, *(replace(WEIGHTED, name=f.__name__, direction=f) for f in DIRECTIONS))


def perturbations():
    """Move only the pending coordinate by one unit. Do not change signal decisions."""
    path = EXAMPLES / "swipe-grid-a4.log.gz"
    for n, (_, before, motion, frames) in enumerate(swipe_holdout.windows(path, "retry-swipes"), 1):
        for i in range(2, len(motion)):
            if not (motion[i - 1].bridged and before[i].report[0]):
                continue
            a, (x, y), b = (o.report[0][0][1] for o in motion[i - 2:i + 1])
            counts = Counter()
            for dx, dy in product((-1, 0, 1), repeat=2):
                if dx or dy:
                    for check in DIRECTIONS:
                        counts[check.__name__] += not check(a, (x + dx, y + dy), b)
            yield n, frames[i].scan, counts


def score(taps, *, translate):
    """Replay entire contacts. Every rejected join must deliver a lift before the tap."""
    counts = Counter()
    for case in swipe_weak.returns(taps, translate=translate, rules=RULES):
        counts["cases"] += 1
        for name, result in case.outcomes.items():
            if result not in ("separate", "joined"):
                raise ValueError("expected a lift or a joined contact")
            if result == "joined":
                if case.outcomes[WEIGHTED.name] != "joined":
                    raise ValueError("joined a previously separate tap")
                counts[name] += 1
                counts[name, case.number] += 1
    return counts


def main():
    print("unchanged controls", dict(Counter(swipe_weak.controls(rules=RULES))))
    print("one-unit changes that rejected a swipe return, out of eight")
    for stroke, scan, counts in perturbations():
        print(stroke, scan, dict(counts))
    print("source, placement, cases, joins", *(r.name for r in RULES))
    path = EXAMPLES / "tap-onsets-a4.log.gz"
    for name, source in swipe_tap_onsets.sources(path, log=lambda *args: None):
        taps = list(source)
        for translate in (False, True):
            counts = score(taps, translate=translate)
            print(name, "aligned" if translate else "original", counts["cases"],
                  *(counts[r.name] for r in RULES))


if __name__ == "__main__":
    main()
