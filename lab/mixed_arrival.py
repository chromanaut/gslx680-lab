"""Experiment 175. Test neighbor evidence before and during a visible contact."""

import argparse
from collections import Counter, defaultdict
from functools import partial

from lab import (confirm_pairs, confirmed_retry, false_pairs, live_pairs, margin_probe,
                 mixed_reference, mixed_wide, neighbor_gates, pair_shape)
from lab.centered_retaps import reference_values
from lab.peaks import local_peaks
from lab.retap_timing import rises


def overlap(cells, before, now):
    """Require the same unshifted cell outside the visible finger's neighborhoods."""
    return any(before[c] >= 24 and now[c] >= 24 for c in cells)


class Arrival(mixed_reference.Held):
    def __init__(self, rule):
        super().__init__("Quiet")
        if rule not in ("Before", "Either"):
            raise ValueError("unknown arrival rule")
        self.arrival = rule
        self.before = None
        self.streak = 0

    def advance(self, row, shifts, result, anchor):
        changed = tuple(shifts) != self.shifts
        selected = super().advance(row, shifts, result, anchor)
        if changed or self.hold is None:
            self.before = None
        if self.hold is not None and not result.ordinary and selected is not None:
            self.before = rises(range(140), row[:140], selected)
        if self.prior is None:
            self.streak = 0
        return selected

    def point(self, raw, shifts, anchor, previous):
        point = super().point(raw, shifts, anchor, previous)
        if self.current is None:
            return None
        candidate = self.current.candidate
        if not pair_shape.wide(self.current.support):
            self.streak = 0
        elif self.prior is None or self.prior.candidate.peak != candidate.peak:
            self.streak = 1
        else:
            self.streak += 1
        # Both rules only restrict new Wide admissions, never a continuing ID.
        if point is None or confirm_pairs.confirm("Close", candidate, None, previous) is not None:
            return point
        if self.before and overlap(candidate.support, self.before, rises(range(140), raw[:140], anchor)):
            return point
        if self.arrival == "Either" and self.streak >= 3:
            return point


def variants(rows, *, include_retry=False):
    retry = list(margin_probe.predictions(rows, model=confirmed_retry.Confirmed()))
    if include_retry:
        yield "Retry", retry
    for rule in ("Quiet", "Before", "Either"):
        check = mixed_reference.Held(rule) if rule == "Quiet" else Arrival(rule)
        outputs = mixed_wide.replay(rows, check=check)
        false_pairs.verify(retry, outputs, rule)
        yield rule, outputs


def extended(level, longer):
    """Change one neighbor before arrival or extend the supported plateau by four scans."""
    for name, data, start, end in pair_shape.challenges():
        if name not in ("Band", "Local"):
            continue
        rows = list(data)
        if level:
            row = list(rows[start - 1])
            row[52] = level
            rows[start - 1] = tuple(row)
        if longer:
            rows[start + 4:start + 4] = [rows[start + 3]] * 4
            end += 4
        yield name, rows, start, end


def stress(*, model=None):
    if model is None:
        model = partial(variants, include_retry=True)
    mixed_wide.stress(model)
    for level, longer in ((23, False), (24, False), (0, True), (24, True)):
        results = false_pairs.stress(cases=partial(extended, level, longer), model=model,
                                     tail=8 if longer else 4, score_early=bool(level))
        for key, counts in results.items():
            print(level, "long" if longer else "short", *key, dict(counts))


def evidence(frames, outputs, targets):
    """Describe Quiet's decisions on the original 508 scans after tracking."""
    model = confirmed_retry.Confirmed()
    check = Arrival("Before")
    counts = defaultdict(Counter)
    for i, f in enumerate(frames):
        row, shifts = f.samples, model.shift
        result = model.report(f.scan, row)
        anchor = check.advance(row, shifts, result, model.reference.anchor)
        if i not in targets:
            continue
        shape = pair_shape.measure(row, shifts, anchor)
        previous = dict(outputs[i - 1].report[0])
        if len(outputs[i].report[0]) == 2:
            tracked = confirm_pairs.confirm("Close", shape.candidate, None, previous)
            group = "tracked" if tracked is not None else "new"
        else:
            group = "eligible" if shape else "unsupported"
        # Even rejected peaks have a known location in these two-peak scans.
        levels = [v + s for v, s in zip(row, shifts, strict=True)]
        peak, = [c for c in local_peaks(levels) if shifts[c]]
        cells = confirm_pairs.neighbors(row, shifts, levels, peak)
        now = rises(range(140), row[:140], anchor)
        before = check.before
        counts[group].update(scans=1, before=bool(before) and any(before[c] >= 24 for c in cells),
                             during=any(now[c] >= 24 for c in cells),
                             same=bool(before) and overlap(cells, before, now))
    return counts


def score(kind, name, n, frames, start):
    rows = [f.samples for f in frames]
    tap = neighbor_gates.tap(frames, name, n) if kind == "held" else None
    reference = [len(local_peaks(reference_values(start, f))) == 2 for f in frames[live_pairs.RETURN:]]
    targets = set()
    if any(reference):
        mixed_wide.diagnose(frames, mixed_wide.replay(rows), reference, targets=targets)
    outputs = dict(variants(rows))
    quiet = outputs["Quiet"]
    summary = {}
    for rule, out in outputs.items():
        counts = mixed_wide.measure(kind, name, frames, start, out, tap, reference)
        counts.update(neighbor_gates.compare(frames, quiet, out))
        counts["targets"] = len(targets)
        counts["recovered"] = sum(len(out[i].report[0]) == 2 for i in targets)
        summary[rule] = counts
    return summary, evidence(frames, quiet, targets) if targets else {}


def audit(device):
    totals, groups = defaultdict(Counter), defaultdict(Counter)
    for args in neighbor_gates.paired_captures(device):
        _, name, n, _, _ = args
        summary, trace = score(*args)
        for rule, counts in summary.items():
            totals[rule].update(counts)
            if counts["pair_scans"] or counts["changed"]:
                print(device, name, n, rule, dict(+counts))
        for group, counts in trace.items():
            groups[group].update(counts)
    for key, counts in (totals | groups).items():
        print(device, "total", key, dict(+counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--noise", action="store_true", help="replay recorded controls with and without a bottom hold")
    mode.add_argument("--stress", action="store_true", help="vary disturbance timing")
    args = parser.parse_args()
    if args.noise:
        mixed_wide.noise(variants)
    elif args.stress:
        stress()
    else:
        for device in ("a4", "a4lite"):
            audit(device)
