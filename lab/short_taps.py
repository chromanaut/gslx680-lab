"""Experiment 160. Does one scan of confirmation lose short taps after interrupted startup?"""

import argparse
from collections import Counter
from itertools import groupby
from typing import NamedTuple

from lab import held, live_pairs, reference_age, reference_retry
from lab.baseline import starts
from lab.retap_deficit import Correction
from lab.slow_approach import steps


SKIPS = (2, 4, 6)


def tap_window(name, number):
    """Return the half-open cue interval for a center tap, in post-calibration indices."""
    if name == "grid-onsets":
        tap = held.ONSET_TRIALS[number - 1][1]
    elif name in ("grid-lifts", "distant-lifts"):
        tap = held.GRID_RETAPS[number - 1]
    elif name == "distant-movement":
        tap = True
    elif name == "secondary-pairs":
        schedule = live_pairs.actions(*live_pairs.ROUNDS[number - 1])
        if schedule[live_pairs.RETURN] == "Tap center":
            return live_pairs.RETURN, next(i for i in sorted(schedule) if i > live_pairs.RETURN)
        return None
    else:
        return None
    if tap:
        return held.BEFORE_SECOND + held.SECOND_WINDOW + held.GRID_TAP_DELAY, None
    return None


class Score(NamedTuple):
    hits: int
    runs: int
    early: int
    late: int
    onset: int | None
    release: int | None


def score(outputs, begin, end):
    """Score [begin, end) inside a single gesture. Count separate presses even outside it."""
    if not 0 <= begin < end <= len(outputs):
        raise ValueError("expected a complete tap interval")
    points = [i for i, out in enumerate(outputs) if out.report[0]]
    runs = sum(not i or not outputs[i - 1].report[0] for i in points)
    early = sum(i < begin for i in points)
    late = sum(i >= end for i in points)
    hits = len(points) - early - late
    if not hits:
        return Score(0, runs, early, late, None, None)
    # Measure only the first and last runs that overlap the intended tap.
    first, last = points[early], points[early + hits - 1]
    while first and outputs[first - 1].report[0]:
        first -= 1
    while last + 1 < len(outputs) and outputs[last + 1].report[0]:
        last += 1
    return Score(hits, runs, early, late, first - begin, last + 1 - end)


def intervals(frames):
    """Untouched-reference crossings after the initial finger has lifted."""
    if not frames[0].down:
        raise ValueError("missing startup hold")
    for down, indices in groupby(range(len(frames)), key=lambda i: frames[i].down):
        if down:
            span = list(indices)
            if span[0]:
                yield span[0], span[-1] + 1


def crossings(frames, scans):
    """Compare untouched, raw and corrected peaks independently of publication."""
    rows = [f.samples for f in frames]
    model = steps(rows, "Wait", history=reference_retry.Retry(4), model=Correction(18))
    for frame, (_, row, shifts, _, paused, _) in zip(frames, model, strict=True):
        if frame.scan in scans:
            level = max(a + b for a, b in zip(row[:140], shifts[:140], strict=True))
            yield frame.scan, frame.peak, max(row[:140]), level, paused


def counts(result):
    return Counter(hits=result.hits, miss=int(not result.hits), split=int(result.runs > 1),
                   early_only=int(not result.hits and result.early > 0 and not result.late),
                   single=int(result.hits == 1), delayed=int((result.onset or 0) > 0),
                   early_release=int((result.release or 0) < 0), late_release=int((result.release or 0) > 0))


def recorded(device):
    totals = Counter()
    cases = {("a4", "grid-onsets", 1): (632,), ("a4", "grid-onsets", 3): (602, 603, 604),
             ("a4lite", "slow-singles", 1): (976,)}
    summary = {skip: {rule: Counter() for rule in ("Retry", "Confirm")} for skip in SKIPS}
    for kind, name, n, frames in reference_age.captures(device):
        if kind != "held":
            continue
        rows = [f.samples for f in frames]
        tap = tap_window(name, n)
        spans = list(intervals(frames))
        target = None
        if tap:
            left, right = tap
            target, = [(i, j) for i, j in spans if i >= left and (right is None or j <= right)]
            totals["taps"] += 1
            totals["tap samples"] += target[1] - target[0]
        totals["starts"] += 1
        totals["intervals"] += len(spans)
        if scans := cases.get((device, name, n)):
            print(device, name, n, "scan, untouched, raw, corrected, paused", *crossings(frames, scans))
        for skip in SKIPS:
            immediate = reference_retry.replay(rows, skip, "Retry")
            confirmed = reference_retry.replay(rows, skip, "Confirm")
            for rule, outputs in (("Retry", immediate), ("Confirm", confirmed)):
                reference_age.audit(frames, outputs)
                if target:
                    i, j = target
                    result = score(outputs[left:right], i - left, j - left)
                    summary[skip][rule].update(counts(result))
                    if skip == 4 or immediate[left:right] != confirmed[left:right]:
                        print(device, name, n, skip, rule, "tap", frames[i].scan, j - i, result)
            if target:
                totals[skip, "changed tap windows"] += immediate[left:right] != confirmed[left:right]
            for i, j in spans:
                before, after = (sum(bool(o.report[0]) for o in col[i:j])
                                 for col in (immediate, confirmed))
                totals[skip, "lost intervals"] += bool(before and not after)
                if (i, j) != target and (before <= 1 or before != after):
                    print(device, name, n, skip, "non-tap", frames[i].scan, j - i, before, after)
    print(device, totals)
    for skip, results in summary.items():
        for rule, values in results.items():
            print(device, skip, rule, values)


def shifted(frames, length, delay):
    """Advance or delay the burst at 575 by shortening or extending the preceding dip."""
    if length not in (1, 2, 3) or delay < -2:
        raise ValueError("expected one to three active scans and at least one dip scan")
    rows = reference_retry.short_tap(frames, length)
    start = 575 - frames[0].scan
    if delay < 0:
        del rows[start + delay:start]
    else:
        dip = start - 3
        rows[dip:dip] = [rows[dip]] * delay
    return rows, start + delay


def burst_score(frames, length, delay, skip, rule):
    rows, start = shifted(frames, length, delay)
    out = reference_retry.replay(rows, skip, rule)
    # Use only the pulse and quiet-tail checks here. The synthetic
    # target replaces the original reference timing.
    reference_age.audit(frames[:len(rows)], out)
    left = live_pairs.RETURN
    return score(out[left:], start - left, start + length - left)


def constructed(frames):
    for skip in SKIPS:
        for length in (1, 2, 3):
            for delay in range(-2, 8):
                for rule in ("Retry", "Confirm"):
                    yield skip, length, delay, rule, burst_score(frames, length, delay, skip, rule)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recorded", action="store_true", help="audit full recorded starts on both devices")
    if parser.parse_args().recorded:
        for device in ("a4", "a4lite"):
            recorded(device)
        return
    frames = list(starts("margin-lifts-a4"))[1][1]
    for (skip, length), group in groupby(constructed(frames), key=lambda row: row[:2]):
        totals = {"Retry": Counter(), "Confirm": Counter()}
        seen = {"Retry": [], "Confirm": []}
        for _, _, delay, rule, result in group:
            totals[rule].update(counts(result))
            if result.hits:
                seen[rule].append(delay)
        for rule, values in totals.items():
            print(skip, length, rule, "delays detected", seen[rule], values)


if __name__ == "__main__":
    main()
