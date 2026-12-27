"""Experiment 178. Compare uninterrupted center holds after a bottom tap at startup."""

import argparse
from itertools import groupby
from pathlib import Path
from statistics import median
from typing import NamedTuple

from lab import live_pairs, quiet_margin, reference_age, slow_lifts
from lab.baseline import starts_from_log
from lab.centered_retaps import reference_values
from lab.confirmed_retry import Confirmed
from lab.coordinates import THRESHOLD, position
from lab.paths import EXAMPLES
from lab.recovery_audit import five, hold


class Trial(NamedTuple):
    label: str
    counts: dict
    reference: list
    runs: list
    missed: dict
    initial: tuple
    returning: tuple


def intervals(scans):
    """Inclusive spans of consecutive scan numbers."""
    for _, group in groupby(enumerate(scans), lambda pair: pair[1] - pair[0]):
        values = [scan for _, scan in group]
        yield values[0], values[-1]


def placement(start, frames):
    """Median position and peak on reference-active scans, in sensor units."""
    points = [position(reference_values(start, f)) for f in frames if f.down]
    if not points or "bezel" in points:
        raise ValueError("missing screen placement or unexpected bezel contact")
    x, y = zip(*points, strict=True)
    return median(x), median(y), median(f.peak for f in frames if f.down)


def score(start, frames):
    outputs = live_pairs.verify(frames, tag="j")
    reference_age.audit(frames, outputs)
    left = live_pairs.RETURN
    if not start.rule.paused or not any(slow_lifts.region(p) == "bottom"
                                       for out in outputs[:left] for _, p in out.report[0]):
        raise ValueError("missing bottom interruption")
    if outputs[left - 1].pulse:
        raise ValueError("startup contact still active at return cue")
    reports = [slow_lifts.Output(o.report, o.pulse, False) for o in outputs]
    counts = slow_lifts.score(start, frames, reports)
    if not counts["center"] or counts["bottom"] or counts["pairs"] or counts["bottom_runs"]:
        raise ValueError("expected a single center hold after startup")

    counts.update(hold(frames[left:], outputs[left:]))
    control = hold(frames[left:], five([f.samples for f in frames])[left:])
    counts["five_hits"] = control["hold_hits"]
    counts["five_runs"] = control["runs"]
    model = Confirmed()
    readings = [quiet_margin.observe(model, f.scan, f.samples) for f in frames]
    active = [f.scan for f in frames[left:] if f.down]
    seen = [f.scan for f, r in zip(frames[left:], readings[left:], strict=True) if r.reported]
    missed = {f.scan: r for f, r in zip(frames[left:], readings[left:], strict=True)
              if f.down and not r.reported}
    counts["low"] = sum(r.peak < THRESHOLD for r in missed.values())
    counts["provisional"] = sum(r.provisional for r in missed.values())
    counts["unsupported"] = len(missed) - counts["low"] - counts["provisional"]
    raw = [max(f.samples[:140]) for f in frames[left:] if f.down]
    ordinary = [v for v in raw if v >= THRESHOLD]
    counts["raw"] = len(ordinary)
    if ordinary:
        counts["raw_range"] = min(ordinary), max(ordinary)
    first = active[0] - frames[0].scan
    counts["crossing"] = readings[first - 1].peak, readings[first].peak
    runs = list(intervals(seen))
    counts["new"] = sum(a > active[-1] for a, _ in runs)
    counts["late"] = sum(s > active[-1] for s in seen)
    return counts, list(intervals(active)), runs, missed


def trials(path, mode="retry-holds"):
    starts = list(starts_from_log(path, expected=mode))
    for label, (start, frames) in zip(live_pairs.LIFT_ROUNDS[mode], starts[1::2], strict=True):
        if label in ("gentle", "normal"):
            schedule = live_pairs.lift_actions(label)
            bottom, _, left, lift = sorted(schedule)
            initial = placement(start, frames[:bottom])
            returning = placement(start, frames[left:lift])
            yield Trial(label, *score(start, frames), initial, returning)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", nargs="?", type=Path, default=EXAMPLES / "retry-holds-a4lite.log.gz")
    args = parser.parse_args()
    for path, mode in ((EXAMPLES / "retry-lifts-a4lite.log.gz", "retry-lifts"),
                       (args.log, "retry-holds")):
        for n, trial in enumerate(trials(path, mode), 1):
            label, c, active, runs, missed, initial, returning = trial
            print(mode, n, label, "reference", active, "reported", runs)
            print("  Median (x, y, peak)", initial, "to", returning)
            print("  Corrected peak at reference onset", c["crossing"])
            print(f"  Raw {c['raw']} hits {c.get('raw_range')}, Five {c['five_hits']} hits in {c['five_runs']} runs")
            print(f"  {c['hold_hits']}/{c['hold_scans']} in {c['runs']} runs, "
                  f"{c['gaps']} internal misses, {c['low']} low, {c['unsupported']} unsupported, "
                  f"{c['provisional']} pending confirmation")
            print("  Release offset", c.get("center_end"), "late scans", c["late"],
                  "new runs after reference", c["new"], "extra points", c["extra"])
            for a, b in intervals(missed):
                group = [missed[i] for i in range(a, b + 1)]
                print(f"  {a}–{b} missed, {sum(r.peak < THRESHOLD for r in group)} low, "
                      f"closest shortfall {min(r.gap for r in group)}")


if __name__ == "__main__":
    main()
