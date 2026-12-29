"""Experiment 198. Compare recorded tap onsets with returns inside interrupted swipes."""

import argparse
from collections import Counter
from itertools import groupby
from pathlib import Path
from typing import NamedTuple

from lab import held, swipe_grid, swipe_holdout, swipe_weak
from lab.baseline import starts_from_log
from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD, centroid
from lab.paths import EXAMPLES
from lab.swipe_continuation import KEEP, distance
from lab.swipe_delivery import RISE, boundary
from lab.swipe_weak import WEIGHTED, WEIGHT_RISE, weight


class Change(NamedTuple):
    step: int
    peak: int
    local: int

    def fits(self, limits):
        return all(x <= limit for x, limit in zip(self, limits, strict=True))


def change(step, previous, current):
    return Change(step, max(current[:140]) - max(previous[:140]), weight(current) - weight(previous))


def gaps():
    """Use only actual weak-to-ordinary transitions inside the original A4 strokes."""
    path = EXAMPLES / "swipe-grid-a4.log.gz"
    for n, (_, before, motion, frames) in enumerate(swipe_holdout.windows(path, "retry-swipes"), 1):
        for i in range(1, len(frames)):
            if not (motion[i - 1].bridged and before[i].report[0]):
                continue
            old = frames[i - 1].samples
            step = distance(motion[i - 1].report[0][0][1], before[i].report[0][0][1])
            following = weight(frames[i + 1].samples) - weight(old) if before[i + 1].report[0] else None
            yield n, frames[i].scan, change(step, old, frames[i].samples), following


def fresh_taps(path, log=print):
    """Keep whole blocks. A response can cross the next identical spoken cue."""
    for n, (cue, before, motion, frames) in enumerate(swipe_holdout.windows(path, "retry-taps"), 1):
        rows = [f.samples for f in frames]
        if any(out.extra for out in before):
            raise ValueError("unexpected recovered tap")
        if any(rule.replay(rows, before) != motion for rule in (RISE, WEIGHTED)):
            raise ValueError("unexpected change to single tap")
        # KEEP identifies signal excursions for inspection only. Keep the
        # controller's ordinary threshold for all contact and replay inputs.
        active = list(swipe_holdout.runs(before))
        peaks = []
        for strong, group in groupby(frames, lambda f: f.screen_peak >= KEEP):
            if strong:
                samples = list(group)
                top = max(samples, key=lambda f: f.screen_peak)
                peaks.append(top.screen_peak)
                if top.screen_peak < THRESHOLD:
                    point = centroid(top.samples, top.samples.index(top.screen_peak))
                    log("below onset", top.screen_peak, len(samples), "scans, peak position", point)
        if sum(p >= THRESHOLD for p in peaks) != len(active):
            raise ValueError("split or missing ordinary report")
        log("block", n, cue, "peaks", peaks, "contacts", len(active))
        for tap in active:
            if tap.first == 0 or tap.last + 2 >= len(rows):
                raise ValueError("incomplete tap")
            yield cue, rows[tap.first:tap.last + 1]


def lite_taps():
    """Use the four paced retaps and the four delivery retaps, in cue order."""
    for name, mode in (("paced", "retry-paced"), ("delivery", "retry-delivery")):
        path = EXAMPLES / f"swipe-{name}-a4lite.log.gz"
        for n, (cue, before, _, frames) in enumerate(swipe_holdout.windows(path, mode), 1):
            if (mode == "retry-paced" and n >= 9) or cue == swipe_grid.RETAP:
                _, tap = swipe_holdout.runs(before)
                rows = [f.samples for f in frames]
                for rule in (RISE, WEIGHTED):
                    if boundary(rule.replay(rows, before), tap.first) != "separate":
                        raise ValueError("changed physical Lite retap")
                yield [f.samples for f in frames[tap.first:tap.last + 1]]


def gentle_taps(device):
    """Use each bank's untouched reference, independent of held-start corrections."""
    path = EXAMPLES / f"grid-onsets-{device}.log.gz"
    trials = list(starts_from_log(path, expected="grid-onsets"))[1::2]
    cue = held.BEFORE_SECOND + held.SECOND_WINDOW + held.GRID_TAP_DELAY
    for (start, frames), (_, retap) in zip(trials, held.ONSET_TRIALS, strict=True):
        active = [i for i in range(cue, len(frames)) if frames[i].down]
        if not retap:
            if active:
                raise ValueError("unexpected touch after lift")
            continue
        if (not active or active[0] == cue or active[-1] + 24 >= len(frames)
                or len(active) != active[-1] - active[0] + 1):
            raise ValueError("missing, split or incomplete reference tap")
        tap = [tuple(reference_values(start, frames[i])) for i in active]
        if any(max(row[:140]) != frames[i].peak or row[140] >= THRESHOLD
               for i, row in zip(active, tap, strict=True)):
            raise ValueError("unexpected reference peak or Home")
        yield tap


def compare(taps, controls, *, translate, log=print):
    """Score first-clear delivery. A following point is diagnostic only."""
    counts = Counter()
    # Tightest independent upper bounds that still keep every observed swipe.
    changes = [delta for _, _, delta, _ in controls]
    limits = Change(*(max(column) for column in zip(*changes, strict=True)))
    for case in swipe_weak.returns(taps, translate=translate):
        counts["cases"] += 1
        for rule in (RISE, WEIGHTED):
            result = case.outcomes[rule.name]
            if result not in ("joined", "separate"):
                raise ValueError("unexpected cancellation")
            counts[rule.name] += result == "joined"
        if case.outcomes[WEIGHTED.name] != "joined":
            continue
        delta = change(case.step, case.previous, case.tap[0])
        counts["within"] += delta.fits(limits)
        witnesses = [(n, scan) for n, scan, d, _ in controls if delta.fits(d)]
        counts["witness"] += bool(witnesses)
        counts["source", case.number] += 1
        following = weight(case.tap[1]) - weight(case.previous) if len(case.tap) > 1 else None
        counts["single"] += following is None
        counts["next"] += following is not None and following > WEIGHT_RISE
        log("source", case.number, "stroke", case.stroke, "gap", case.gap,
            delta, "inside", witnesses, "next", following)
    return counts


def sources(path, log=print):
    fresh = list(fresh_taps(path, log=log))
    groups = [("Lite retaps", lite_taps()), ("A4 held", gentle_taps("a4")),
              ("Lite held", gentle_taps("a4lite"))]
    for cue in dict.fromkeys(block[0] for block in swipe_grid.TAPS):
        groups.append((cue, [tap for label, tap in fresh if label == cue]))
    return groups


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?", default=EXAMPLES / "tap-onsets-a4.log.gz")
    groups = sources(parser.parse_args().log)
    controls = list(gaps())
    for n, scan, delta, following in controls:
        print("swipe", n, "scan", scan, delta, "next", following)
    for name, source in groups:
        taps = list(source)
        print(name, "first weights", [weight(t[0]) for t in taps])
        for translate in (False, True):
            label = "aligned" if translate else "original"
            result = compare(taps, controls, translate=translate)
            print(name, label, "cases", result["cases"], "peak joins", result[RISE.name],
                  "weight joins", result[WEIGHTED.name], "within", result["within"],
                  "witness", result["witness"], "single", result["single"], "next", result["next"])


if __name__ == "__main__":
    main()
