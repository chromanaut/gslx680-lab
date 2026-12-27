"""Experiment 177. Measure quiet scans and replay idle data after real lift corrections."""

import argparse
from collections import Counter, defaultdict
from copy import deepcopy
from typing import NamedTuple

from lab import (bank_replay, confirmed_retry, live_pairs, neighbor_gates, rebound_shape,
                 weak_grace)
from lab.centered_retaps import reference_values
from lab.coordinates import NOISE, THRESHOLD
from lab.peaks import NEIGHBORS
from lab.retap_timing import rises
from lab.snapshot_support import Decision


GUARD = 8
QUIET = 32
LENGTH = 256


class Reading(NamedTuple):
    peak: int
    shifted: int | None
    independent: float | None
    gap: float
    reported: bool
    provisional: bool


def observe(model, scan, row):
    """Measure the immediate publication paths before a rejection can replace the reference."""
    shifts, anchor = model.shift, model.reference.anchor
    result = model.report(scan, row)
    levels = [v + s for v, s in zip(row[:140], shifts[:140], strict=True)]
    high = max(levels)
    shifted = max((v for v, s in zip(levels, shifts[:140], strict=True) if s), default=None)
    gap = max(0, THRESHOLD - high)
    independent = None
    if model.paused and shifted is not None:
        # An older reference can arm the next scan, never publish this one.
        peak = levels.index(high)
        delta = rises(range(140), row[:140], anchor)
        near = NEIGHBORS[peak]
        ordered = sorted((delta[c] for c in near), reverse=True)
        independent = max((delta[c] for c in near if not shifts[c]), default=None)
        raw_gap = max(0, THRESHOLD - max(row[:140]))
        if independent is None:
            gap = raw_gap
        else:
            corrected_gap = max(gap, NOISE - delta[peak], NOISE - ordered[1],
                                NOISE // 2 - ordered[2], model.leader_limit - independent)
            gap = min(raw_gap, corrected_gap)
    if (gap == 0) != result.screen or result.home:
        raise ValueError(f"unexpected publication or Home on scan {scan}")
    return Reading(high, shifted, independent, gap, result.screen, model.decision == Decision.OLDER)


class Stats:
    def __init__(self):
        self.counts = Counter()
        self.maxima = {}
        self.min_gap = None

    def add(self, reading, previous):
        self.counts.update(scans=1, reports=reading.reported, onsets=reading.reported and not previous,
                           provisional=reading.provisional, crossings=reading.peak >= THRESHOLD)
        for key in ("peak", "shifted", "independent"):
            value = getattr(reading, key)
            if value is not None:
                self.maxima[key] = max(value, self.maxima.get(key, value))
        if self.min_gap is None or reading.gap < self.min_gap:
            self.min_gap = reading.gap

    def summary(self):
        return dict(+self.counts) | self.maxima | {"min_gap": self.min_gap}


def active(frame):
    return max(frame.peak, frame.bezel) >= THRESHOLD


def groups(frames):
    """Use untouched calibration only to label observations, never to detect a touch."""
    down = [active(f) for f in frames]
    last = max((i for i, value in enumerate(down) if value), default=-1)
    for i, value in enumerate(down):
        if value:
            yield "contact"
        elif not any(down[max(0, i - QUIET):i + QUIET + 1]):
            yield "quiet"
        elif not any(down[max(0, i - GUARD):i + GUARD + 1]):
            yield "near"
        elif i > last:
            yield "final"
        else:
            yield "boundary"


def audit(device):
    totals = Counter()
    stats = defaultdict(Stats)
    for kind, name, n, frames, start in neighbor_gates.paired_captures(device):
        model = confirmed_retry.Confirmed()
        previous = False
        run = 0
        for i, (f, group) in enumerate(zip(frames, groups(frames), strict=True)):
            reading = observe(model, f.scan, f.samples)
            if kind == "idle":
                if group != "quiet" or reading.shifted is not None:
                    raise ValueError("invalid idle control")
                group = "idle"
            elif reading.shifted is None:
                group = "initial " + group
            else:
                group = ("paused " if model.paused else "direct ") + group
            stats[group].add(reading, previous)
            if group.endswith(("near", "quiet")) and reading.peak >= THRESHOLD:
                print(device, name, n, f.scan, group, "crossing", reading)
            if not active(f) and reading.reported:
                run += 1
                totals["longest_clear_run"] = max(run, totals["longest_clear_run"])
                print(device, name, n, f.scan, group, "continued" if previous else "new", reading)
            else:
                run = 0
            if name == "retry-lifts" and n == 1 and i >= live_pairs.RETURN and active(f):
                stats["split hold" if reading.reported else "split misses"].add(reading, previous)
            previous = reading.reported
        totals.update(starts=1, scans=len(frames), corrected=any(model.shift), paused=model.paused)
    print(device, dict(totals))
    for group, data in stats.items():
        print(device, group, data.summary())
    return stats


def settled(frames):
    """Copy the detector after the join opportunity and eight clear, corrected scans."""
    model = confirmed_retry.Confirmed()
    quiet = 0
    for f in frames:
        result = model.report(f.scan, f.samples)
        if (any(model.shift) and f.scan > model.state + 1 and not active(f)
                and not result.screen and not result.home):
            quiet += 1
            if quiet == GUARD:
                # The diagnostic log is write-only and needn't be cloned for each replay.
                model.shifts.clear()
                return f.scan + 1, model
        else:
            quiet = 0
    raise ValueError("no settled correction")


def background(start, scan, source, frames):
    """Take a contiguous idle segment, aligned to the held start's next bank."""
    skip = (start.index + scan - source.index - frames[0].scan) % 2
    body = frames[skip:skip + LENGTH]
    if len(body) != LENGTH:
        raise ValueError("short idle recording")
    for i, f in enumerate(body):
        index = start.index + scan + i
        if f.scan != body[0].scan + i or active(f):
            raise ValueError("idle phase or contact mismatch")
        yield bank_replay.rebase(reference_values(source, f), start, index)


def transfers(device):
    idle, held = [], []
    totals = Counter()
    stats = defaultdict(Stats)
    for kind, name, n, frames, start in neighbor_gates.paired_captures(device):
        if kind == "idle":
            idle.append((start, frames))
        else:
            held.append((start, *settled(frames)))
    for start, scan, saved in held:
        totals["held"] += 1
        group = "paused" if saved.paused else "direct"
        for source, quiet in idle:
            model = deepcopy(saved)
            previous = False
            totals["trials"] += 1
            for i, row in enumerate(background(start, scan, source, quiet), scan):
                reading = observe(model, i, row)
                if model.shift != saved.shift:
                    raise ValueError("transfer changed correction")
                stats[group].add(reading, previous)
                if i >= scan + GUARD:
                    stats[group + " after splice"].add(reading, previous)
                previous = reading.reported
    print(device, "transfers", len(idle), dict(totals))
    for group, data in stats.items():
        print(device, group, data.summary())
    return stats


def synthetic():
    stats = defaultdict(Stats)
    totals = Counter()
    for _, _, window in rebound_shape.idle():
        for _, _, rows in weak_grace.trials(window):
            model = confirmed_retry.Confirmed()
            previous = seen = False
            for i, row in enumerate(rows):
                if i < 9:
                    model.report(i + 17, row)
                    continue
                reading = observe(model, i + 17, row)
                if reading.reported and not previous:
                    stats["onsets"].add(reading, previous)
                elif not reading.reported:
                    stats["rejected"].add(reading, previous)
                previous = reading.reported
                seen |= previous
            totals.update(trials=1, false=seen)
    print("synthetic", dict(totals))
    for group, data in stats.items():
        print(group, data.summary())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--transfers", action="store_true", help="transfer same-device idle backgrounds")
    mode.add_argument("--synthetic", action="store_true", help="replay the rebound trials from Experiment 176")
    args = parser.parse_args()
    if args.synthetic:
        synthetic()
    else:
        for device in ("a4", "a4lite"):
            (transfers if args.transfers else audit)(device)
