"""Experiment 172. Compare five-scan recovery and confirmed retry on identical inputs."""

import argparse
from collections import Counter, defaultdict
from itertools import groupby

from lab import (confirmed_retry, live_pairs, mixed_traces, neighbor_gates,
                 rise_tracking, short_taps)
from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD
from lab.peaks import local_peaks
from lab.recovery import CLOSED, Recovery


def five(rows):
    """Use combined's five-scan rule and ID assignment with the recorded 16-scan baseline."""
    model = Recovery(141, stable=5, window=1024, join=True, bezel=140, baseline=16)
    return list(rise_tracking.predictions(rows, program="combined", model=model))


def interrupted(frames, outputs):
    """A raw touch closed the initial search before a correction or expiry."""
    for f, out in zip(frames, outputs, strict=True):
        state = out.status >> 16
        if state:
            return state == CLOSED and f.scan <= 1040 and max(f.samples) >= THRESHOLD
    raise ValueError("incomplete recovery window")


def hold(frames, outputs):
    """Score one single-finger hold, including any intervening below-threshold scans."""
    active = [i for i, f in enumerate(frames) if f.down]
    reported = [bool(o.report[0]) for o in outputs]
    runs = sum(key for key, _ in groupby(reported))
    hits = [i for i in active if reported[i]]
    gaps = sum(hits[0] < i < hits[-1] and not reported[i] for i in active) if hits else 0
    return Counter(holds=1, hold_scans=len(active), hold_hits=len(hits),
                   missed=not hits, split_holds=runs > 1, runs=runs, gaps=gaps)


def returns(start, frames, outputs, left):
    """Match return IDs to the nearest peak under untouched calibration."""
    counts = Counter()
    ref, previous, owners = {}, {}, {}
    for i in range(left, len(frames)):
        f, out = frames[i], outputs[i]
        ref = mixed_traces.follow(ref, reference_values(start, f))
        points = out.report[0]
        labels = mixed_traces.match(ref, points) if ref else {}
        counts["switches"] += sum(k in previous and previous[k] != v for k, v in labels.items())
        # A report ID can move to a different peak, or the same peak can
        # acquire another ID. Compare adjacent scans only, never across a lift.
        current = {v: k for k, v in labels.items()}
        counts["id_changes"] += sum(k in owners and owners[k] != v for k, v in current.items())
        previous, owners = labels, current
        if len(ref) != 2:
            counts["unexpected_pairs"] += len(points) == 2
            continue
        counts["pair_scans"] += 1
        raw = len(local_peaks(f.samples))
        if len(points) == 2:
            counts["both"] += 1
            counts["raw_two" if raw == 2 else "restored_two"] += 1
            counts["guarded"] += out.extra
        else:
            # Prediction.shifts is the state *after* a scan. Only the preceding
            # scan's corrections could have been used for these coordinates.
            shifts = outputs[i - 1].shifts
            corrected = [v + s for v, s in zip(f.samples, shifts, strict=True)]
            if raw == 1 and len(points) == 1 and not out.extra and len(local_peaks(corrected)) == 2:
                counts["mixed"] += 1
            else:
                counts["other_misses"] += 1
    if counts["pair_scans"]:
        counts["pair_trials"] = 1
        counts["no_pair"] = not counts["both"]
    elif any(f.down for f in frames[left:]):
        counts.update(hold(frames[left:], outputs[left:]))
    return counts


def measure(name, start, frames, outputs, tap):
    counts = neighbor_gates.measure(frames, outputs, tap)
    if name.endswith("-idle"):
        return counts
    if tap:
        left, right, a, b = tap
        timing = short_taps.score(outputs[left:right], a, b)
        counts["tap_scans"] = b - a
        counts["tap_hits"] = timing.hits
    # The early grid experiments cue a retap or no return. In the first
    # two secondary-pairs rounds a separate hold follows the tap.
    if name in ("grid-onsets", "grid-lifts", "distant-lifts", "distant-movement"):
        return counts
    left = tap[1] if tap else live_pairs.RETURN
    if left is not None:
        counts.update(returns(start, frames, outputs, left))
    return counts


def compare(kind, name, n, frames, start):
    if start.channels != tuple(range(141)) or [f.scan for f in frames] != list(range(17, 1042)):
        raise ValueError("expected a complete 16-scan calibrated recording")
    rows = [f.samples for f in frames]
    original = five(rows)
    retry = list(confirmed_retry.predictions(rows))
    tap = neighbor_gates.tap(frames, name, n) if kind == "held" else None
    group = "idle"
    if kind == "held":
        group = "interrupted" if interrupted(frames, original) else "uninterrupted"
    before, after = (measure(name, start, frames, out, tap) for out in (original, retry))
    if kind == "idle" and (before["pulses"] or after["pulses"]):
        raise ValueError(f"activity during idle {name}/{n}")
    diff = neighbor_gates.compare(frames, original, retry)
    diff.update(starts=1, scans=len(rows), gained_taps=after["hits"] > before["hits"],
                lost_taps=after["hits"] < before["hits"], more_runs=after["runs"] > before["runs"] > 0)
    return group, before, after, diff


def audit(device, *, detail=False):
    totals = defaultdict(lambda: (Counter(), Counter(), Counter()))
    for kind, name, n, frames, start in neighbor_gates.paired_captures(device):
        group, before, after, diff = compare(kind, name, n, frames, start)
        if detail:
            print(device, name, n, group, dict(+before), dict(+after), dict(+diff))
        for key in (group, "all"):
            for total, part in zip(totals[key], (before, after, diff), strict=True):
                total.update(part)
    for group, counts in totals.items():
        for label, c in zip(("five", "retry", "change"), counts, strict=True):
            print(device, group, label, dict(+c))
    return dict(totals)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--device", choices=("a4", "a4lite"))
    parser.add_argument("--detail", action="store_true", help="also print per-start counts")
    args = parser.parse_args()
    for device in (args.device,) if args.device else ("a4", "a4lite"):
        audit(device, detail=args.detail)
