"""Experiment 140. Keep a clear reference during a slow approach after a pause."""

from itertools import groupby
from typing import NamedTuple

from lab.baseline import starts
from lab.combined_recovery import disturbances, totals
from lab.coordinates import NOISE, THRESHOLD
from lab.gentle_holds import coverage, transfers
from lab.guard_paths import full_grids
from lab.live_pairs import RETURN
from lab.peaks import NEIGHBORS
from lab.retap_rises import checks
from lab.retap_timing import rises
from lab.single_recovery import Single


RULES = ("Current", "Wait", "Bridge")
LIMIT = THRESHOLD - NOISE


class Reading(NamedTuple):
    screen: bool
    home: bool
    bridged: bool


def supported(row, shifts, anchor, peak, *, leader_limit=24):
    """Apply the same rise checks to a continuing peak just below threshold."""
    delta = rises(range(140), row[:140], anchor)
    neighbors = NEIGHBORS[peak]
    near = sorted((delta[c] for c in neighbors), reverse=True)
    return checks(delta[peak], near)[1] and any(not shifts[c] and delta[c] >= leader_limit for c in neighbors)


def approaching(row, shifts, anchor, age):
    """Allow a gradual rise or require independent support for an abrupt crossing."""
    peak = max(range(140), key=lambda c: row[c] + shifts[c])
    level = row[peak] + shifts[peak]
    if not shifts[peak] or level < LIMIT:
        return False
    # Once armed, keep the reference for up to eight consecutive writes.
    if age or level < THRESHOLD:
        return True
    delta = rises(range(140), row[:140], anchor)
    near = NEIGHBORS[peak]
    return (delta[peak] >= NOISE and sum(delta[c] >= NOISE // 2 for c in near) >= 2
            and any(not shifts[c] and delta[c] >= 24 for c in near))


def steps(rows, rule, *, history=None, model=None):
    """Expose the inputs used for each decision without changing the rule."""
    if rule not in RULES:
        raise ValueError("unknown approach rule")
    if model is None:
        model = Single(tuple(range(141)), 16)
    age = 0
    leader = None
    for scan, row in enumerate(rows, 17):
        shifts = model.shift
        ref = model.reference
        if history is not None and model.paused and ref.anchor is not None and any(shifts[:140]):
            ref.anchor = history(row, shifts, ref.anchor)
        anchor, active = ref.anchor, ref.active
        result = model.report(scan, row)
        bridge = False
        if rule != "Current" and model.paused and anchor is not None and any(shifts[:140]):
            if rule == "Bridge" and leader is not None and not result.screen:
                # Allow at most one scan at the same corrected peak. An
                # ordinary raw point or a bridge cannot arm another bridge.
                peak = max(range(140), key=lambda c: row[c] + shifts[c])
                if (peak == leader and shifts[peak] and LIMIT <= row[peak] + shifts[peak] < THRESHOLD
                        and supported(row, shifts, anchor, peak)):
                    bridge = True
                    ref.anchor, ref.active = anchor, True
            leader = None
            if result.screen and not result.ordinary:
                leader = max(range(140), key=lambda c: row[c] + shifts[c])
            if (not active and not result.screen and not ref.pending and age < 8
                    and approaching(row, shifts, anchor, age)):
                ref.anchor = anchor
                age += 1
            else:
                age = 0
        reading = Reading(result.screen or bridge, result.home, bridge)
        yield reading, row, shifts, ref.anchor, model.paused, result.ordinary


def replay(rows, rule):
    """Screen presence only. Never use the untouched reference or gesture cues."""
    for reading, *_ in steps(rows, rule):
        yield reading


def compare(rows):
    columns = [list(replay(rows, rule)) for rule in RULES]
    if any(len({r.home for r in group}) != 1 for group in zip(*columns, strict=True)):
        raise ValueError("changed Home")
    return columns


def live():
    for name in ("gentle-center-a4lite", "gentle-control-a4lite"):
        for n, (_, frames) in enumerate(list(starts(name))[1::2], 1):
            columns = compare([f.samples for f in frames])
            if any((bool(f.snapshot[0] or f.snapshot[1]), f.home) != r[:2]
                   for f, r in zip(frames, columns[0], strict=True)):
                raise ValueError("current rule disagrees with controller")
            yield name, n, frames, columns


def summary(frames, column):
    reports = [r.screen for r in column[RETURN:]]
    runs = sum(down for down, _ in groupby(reports))
    extra = sum(hit and not f.down for hit, f in zip(reports, frames[RETURN:], strict=True))
    return sum(reports), runs, extra


def previous():
    for exp, n, _, frames in full_grids():
        yield f"{exp}/{n}", frames
    for name in ("secondary-pairs-a4lite", "close-pairs-a4lite", "gentle-idle-a4lite"):
        for n, (_, frames) in enumerate(list(starts(name))[1::2], 1):
            yield f"{name}/{n}", frames


def changes():
    for name, frames in previous():
        columns = compare([f.samples for f in frames])
        for f, current, wait, bridge in zip(frames, *columns, strict=True):
            if current != wait or wait != bridge:
                yield name, f.scan, f.down, current, wait, bridge


def disturbance_scores():
    """Repeat the 90 paired disturbances from experiment 114."""

    def model(start, frames):
        if start.channels != tuple(range(141)) or frames[0].scan != 17:
            raise ValueError("expected a full-grid startup")
        columns = compare([f.samples for f in frames])
        # Injection changes only samples, keeping the untouched labels intact.
        for frame, original, wait, bridge in zip(frames, *columns, strict=True):
            if (original.screen or not frame.down) and not (original.screen == wait.screen == bridge.screen):
                raise ValueError(f"lost report or changed quiet decision at scan {frame.scan}")
        return [[r.screen for r in column] for column in columns]

    return list(totals(scores for _, scores in disturbances(model=model)))


def simulated_holds():
    """Check the same attenuated signals and measured offsets as experiment 139."""
    for key, rows, peaks in transfers():
        yield key, [coverage(peaks, [r.screen for r in column[RETURN:]]) for column in compare(rows)]


def main():
    print("Recording, round, reference scans, then active scans / contacts / outside", *RULES)
    for name, n, frames, columns in live():
        print(name, n, sum(f.down for f in frames[RETURN:]), *(summary(frames, c) for c in columns))
    print("Simulated holds", *RULES)
    for key, results in simulated_holds():
        print(key, *results)
    print("Earlier changes", *RULES)
    for change in changes():
        print(*change)
    for rule, scores in zip(RULES, disturbance_scores(), strict=True):
        print(rule, scores)


if __name__ == "__main__":
    main()
