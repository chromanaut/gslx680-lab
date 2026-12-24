"""Experiment 142. Retry an abrupt crossing against an older quiet scan."""

from collections import deque
from functools import partial
from itertools import groupby

from lab import mixed_peaks, slow_approach, slow_lifts
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.coordinates import NOISE, THRESHOLD
from lab.live_pairs import RETURN
from lab.peaks import screen


# Keep Wait's admission and tracking rules. Independently switch on
# the mixed-point check from experiment 131 to isolate the join.
RULES = {
    "Wait": (0, False, False),
    "Back2": (2, False, False),
    "Back4": (4, False, False),
    "Back8": (8, False, False),
    "Grow4": (4, True, False),
    "Grow8": (8, True, False),
    "Wait+pair": (0, False, True),
    "Grow4+pair": (4, True, True),
}


class History:
    """Look back only across consecutive quiet scans with identical corrections."""

    def __init__(self, depth, confirm=False):
        if depth < 2:
            raise ValueError("at least two quiet scans required")
        self.confirm = confirm
        self.pending = None
        self.quiet = deque(maxlen=depth)
        self.shifts = None

    def __call__(self, row, shifts, anchor):
        pending, self.pending = self.pending, None
        if self.shifts != shifts:
            pending = None
            self.quiet.clear()
            self.shifts = shifts
        raw = row[:140]
        peak = max(range(140), key=lambda c: raw[c] + shifts[c])
        level = raw[peak] + shifts[peak]
        if row[140] + shifts[140] >= THRESHOLD:
            self.quiet.clear()
        elif level < slow_approach.LIMIT:
            self.quiet.append(raw)
        else:
            # Only a direct crossing can start a retry. Pass through the
            # existing checks again at confirmation, one scan later.
            older = self.quiet[0] if len(self.quiet) == self.quiet.maxlen else None
            self.quiet.clear()
            if level < THRESHOLD or max(raw) >= THRESHOLD:
                return anchor
            if pending is not None:
                prior, winner, minimum = pending
                if peak == winner and level >= minimum:
                    older = prior
            if (older is not None and not slow_approach.supported(row, shifts, anchor, peak)
                    and slow_approach.supported(row, shifts, older, peak)):
                if self.confirm and pending is None:
                    self.pending = older, peak, level + NOISE
                else:
                    return older
        return anchor


def replay(rows, rule):
    depth, confirm, mixed = RULES[rule]
    history = History(depth, confirm) if depth else None
    other = partial(mixed_peaks.candidate, "Independent") if mixed else None
    return list(slow_lifts.tracked(rows, "Wait", history=history, mixed_point=other))


def phases(start, frames):
    """Use the untouched calibration only for scoring the missed pair."""
    phases = []
    for frame in frames[RETURN:]:
        points = screen(reference_values(start, frame))[1]
        phases.append(tuple(sorted(slow_lifts.region(p) for p in points)))
    groups = [(key, len(list(group))) for key, group in groupby(phases)]
    if [k for k, _ in groups] != [(), ("center",), ("bottom", "center"), ("bottom",), ()]:
        raise ValueError("expected one center hold, a pair and a bottom hold")
    i = RETURN + groups[0][1]
    for _, count in groups[1:-1]:
        yield slice(i, i + count)
        i += count


def locations(out):
    return {slow_lifts.region(point): label for label, point in out.report[0]}


def target():
    start, frames = list(starts("slow-pairs-a4lite"))[3]
    center, pair, bottom = phases(start, frames)
    rows = [f.samples for f in frames]
    for rule in RULES:
        outputs = replay(rows, rule)
        counts = dict(slow_lifts.score(start, frames, outputs))
        counts["solo"] = sum("center" in locations(o) for o in outputs[center])
        counts["survivors"] = sum("bottom" in locations(o) for o in outputs[bottom])
        counts["bottom_ids"] = sorted({locations(o)["bottom"] for o in outputs[bottom]
                                       if "bottom" in locations(o)})
        yield rule, counts


def main():
    for rule, counts in target():
        print(rule, counts)


if __name__ == "__main__":
    main()
