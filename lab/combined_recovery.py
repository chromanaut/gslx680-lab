"""Experiment 114. Compare recovery combinations on the same scan histories."""

from collections import defaultdict
from itertools import groupby
from typing import NamedTuple

from lab.baseline import starts
from lab.centered_retaps import interval
from lab.distant_recovery import distant
from lab.four_scan import replace_tap
from lab.four_scan_lite import join
from lab.four_scan_rise import replay as four
from lab.guarded_retaps import grid_recordings, pulse_trials
from lab.held import SECOND_CONTACT
from lab.home import BOTTOM_ROW
from lab.home_pause import pulse
from lab.lift_rebound import rebound
from lab.lift_replay import OVERLAPS, RETAPS, intervals
from lab.partial_rise import CASES, GROUPS, paired_frames
from lab.pause_recovery import held, with_edge
from lab.retap_confirm import inject
from lab.retap_continuation import cases
from lab.retap_coverage import Band
from lab.retap_home import Trial
from lab.retap_reference import Reference
from lab.retap_rise_only import proposals_with_home
from lab.retap_timing import delayed, replay as timing
from lab.second_contact import BOTTOM, analyze, matched
from lab.short_gap import SPLIT, replay as ordinary_recovery


RULES = ("Five", "Distance", "Guard", "Partial", "Lower", "Level", "Rise", "Settle")


def replay(start, frames):
    """Independent correction histories, combined only at screen publication."""
    base, rise, level = four(start, frames)
    far = distant(start.channels, frames)
    if far.home != base.home:
        raise ValueError("distance changed Home")
    settle = timing(start, frames, base)["Sustained"]
    refs = (Reference(True, distant_limit=24),
            Reference(True, retain_partial=True, distant_limit=24),
            Reference(True, retain_partial=True, distant_limit=15))
    stream = proposals_with_home(start.channels, frames, pause_home=True)
    rows = []
    deadline = frames[0].scan - 1 + 1024
    for f, (ordinary, extra, paused), direct, with_level, rises, sustained in zip(
            frames, stream, far.screen, level.screen, rise.screen, settle.screen, strict=True):
        samples = f.samples[:start.width]
        guard, partial, lower = (r.step(samples, ordinary, extra, require_neighbor=paused) for r in refs)
        # The temporary paths cannot add a report past the original deadline.
        checked = partial or with_level
        row = (ordinary, direct, guard, partial, lower, checked, partial or rises,
               checked or (sustained and f.scan <= deadline))
        if ordinary and not all(row):
            raise ValueError("lost ordinary report")
        rows.append(row)
    return tuple(zip(*rows, strict=True))


class Score(NamedTuple):
    missed: int
    short: int
    split: int
    full: int
    scans: int
    early: int
    late: int
    clean: int


def score(screen, begin, end, first=0, stop=None):
    """Count split contacts separately from continuous but shortened ones."""
    tap = screen[begin:end]
    runs = sum(active for active, _ in groupby(tap))
    if not tap:
        raise ValueError("empty tap")
    early, late = sum(screen[first:begin]), sum(screen[end:stop])
    return Score(not runs, runs == 1 and not all(tap), runs > 1, all(tap), sum(tap),
                 early, late, runs == 1 and not early and not late)


def totals(results):
    for column in zip(*results, strict=True):
        yield Score(*(sum(field) for field in zip(*column, strict=True)))


def measure(columns, *span):
    return tuple(score(screen, *span) for screen in columns)


def observed(start, frames, bottom=BOTTOM_ROW, *, model=replay):
    """Restore reported bottom contacts outside the recorded center rows."""
    peaks = {f.scan: f.screen_peak for f in frames
             if isinstance(f.point, tuple) and f.point[1] >= bottom}
    band = Band((0,) + start.channels, start.width + 1)
    data = with_edge(start, frames, peaks)
    columns = model(band, data)
    if (columns[0] != tuple(isinstance(f.point, tuple) for f in frames)
            or ordinary_recovery(band, data).home != tuple(f.home for f in frames)):
        raise ValueError("cannot reproduce recorded screen and Home reports")
    return columns


def history(*, model=replay):
    """Keep experiment 110's original tap windows and the following setup holds."""
    groups = defaultdict(list)
    for name, start, frames, tap in cases():
        log = name.rsplit(" ", 1)[0]
        if log in OVERLAPS:
            if len(set(observed(start, frames, model=model))) != 1:
                raise ValueError(f"changed overlap in {name}")
            continue
        columns = model(start, frames)
        if tap:
            groups["History"].append(measure(columns, *tap, 0, tap[1] + 24))
        if log in RETAPS and all(f.down for f in frames[-16:]):
            first = len(frames) - 16
            groups["Following holds"].append(measure(columns, first, len(frames), first))

    lite = list(starts("second-retaps-a4lite"))
    for n, (start, frames) in enumerate(lite):
        columns = model(start, frames)
        if n:
            tap, stop = intervals(frames, n == 10)
            groups["Lite 113"].append(measure(columns, *tap, 0, stop))
        if n < 10:
            first = len(frames) - 16
            groups["Lite holds"].append(measure(columns, first, len(frames), first))
    for log in ("lift-control-a4", "lift-control-repeat-a4"):
        for start, frames in held(log):
            if len(set(observed(start, frames, model=model))) != 1:
                raise ValueError(f"changed lift control in {log}")
    return groups


def pairs(device, *, model=replay):
    """Represent measured bottom reports as in experiments 87 and 112."""
    rounds = held("second-contact-" + device)
    rows = [analyze(s, fs, flag) for (s, fs), flag in zip(rounds, SECOND_CONTACT, strict=True)]
    for i in range(0, len(rows), 2):
        if not list(matched(rows[i:i + 2])):
            continue
        for row, (start, frames) in zip(rows[i:i + 2], rounds[i:i + 2], strict=True):
            gap, begin, end = interval(frames)
            lift = begin - gap
            columns = observed(start, frames, BOTTOM, model=model)
            yield row.second, measure(columns, begin, end, lift)


def grids(*, model=replay):
    """Use the same recorded tap samples in all three timing comparisons."""
    for exp, n, start, frames, _, lift, tap in grid_recordings():
        columns = model(start, frames)
        begin, end = tap
        if begin == end:
            if any(any(s[lift:]) for s in columns):
                raise ValueError(f"activity after lift in {exp}/{n}")
            continue
        yield "Grid", measure(columns, begin, end, lift)
        short, a, b = join(start, frames, lift, begin)
        yield "Short", measure(model(start, short), a, b, lift)
        isolated = short[a - 4:]
        yield "Isolated", measure(model(start, isolated), 4, 4 + b - a, 0)


def disturbances(*, model=replay):
    """Keep early and late activity separate from tap detection."""
    for args in grid_recordings():
        if args[:2] not in CASES:
            continue
        t = Trial(*args)
        for home in (False, True):
            for cells in GROUPS:
                for length in (1, 2, 3):
                    frames = paired_frames(t, cells, length, home=home)
                    yield home, measure(model(t.start, frames), *t.tap, t.lift)


def stress(*, model=replay):
    """Positive counts in these no-tap intervals are false reports."""
    for name, start, frames, _ in cases():
        if name == "centered 8":
            for extra in (64, 143, 195):
                trial, span = replace_tap(start, frames, -128, extra, 4)
                yield f"Immediate +{extra}", tuple(sum(s[span]) for s in model(start, trial))
        if name == SPLIT:
            _, quiet = rebound(frames)
            trial = delayed(start, frames, quiet, 0)
            yield "After retap", tuple(sum(s[quiet]) for s in model(start, trial))
    t = next(Trial(*args) for args in grid_recordings() if args[:2] == (94, 5))
    for home in (False, True):
        frames = pulse(t, t.lift - 1, 1) if home else t.frames.copy()
        for i in range(t.lift + 6, t.lift + 9):
            frames[i] = inject(t.start, frames[i], dict.fromkeys((62, 67, 72, 77), 0))
        yield f"Zero, Home {home}", tuple(sum(s[t.lift:]) for s in model(t.start, frames))


def compare(model, rules):
    groups = history(model=model)
    for device in ("a4", "a4lite"):
        for bottom, scores in pairs(device, model=model):
            groups[device + (" bottom" if bottom else " control")].append(scores)
    for label, scores in grids(model=model):
        groups[label].append(scores)
    for channels, frames, tap in pulse_trials():
        band = Band(channels, len(channels) - 1)
        groups["Bottom pulse"].append(measure(model(band, frames), *tap, 1))
    for home, scores in disturbances(model=model):
        groups["Paired with Home" if home else "Paired"].append(scores)
    print("Missed, short, split, full, scans, early, late, clean")
    for label, rows in groups.items():
        print(label, len(rows))
        for rule, result in zip(rules, totals(rows), strict=True):
            print(rule, *result)
    print("False scans", *rules)
    for label, counts in stress(model=model):
        print(label, *counts)


def main():
    compare(replay, RULES)


if __name__ == "__main__":
    main()
