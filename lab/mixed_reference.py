"""Experiment 174. Keep a separate reference for a possible second finger."""

import argparse
from collections import Counter, defaultdict

from lab import (clear_reference, confirmed_retry, false_pairs, live_pairs, margin_probe,
                 mixed_wide, neighbor_gates, pair_shape)
from lab.centered_retaps import reference_values
from lab.peaks import local_peaks


class Held(mixed_wide.Wide):
    """Keep Wide's confirmation separate from the single-contact reference."""

    def __init__(self, rule):
        super().__init__()
        if rule not in ("Margin", "Cluster", "Quiet"):
            raise ValueError("unknown held reference rule")
        self.rule = rule
        self.shifts = None
        self.hold = None

    def advance(self, row, shifts, result, anchor):
        super().advance(row, shifts, result, anchor)
        applied = tuple(shifts)
        enabled = any(applied) and not result.home
        if not enabled or applied != self.shifts:
            self.prior = None
            self.hold = None
        self.shifts = applied
        if not enabled:
            return anchor
        if self.hold is None:
            self.hold = clear_reference.Hold("Margin" if self.rule == "Quiet" else self.rule)
        # Quiet checks the shifted peak even on the first blank after a report.
        return self.hold(row, shifts, result, anchor, reset_on_release=self.rule != "Quiet")


def variants(rows):
    retry = list(margin_probe.predictions(rows, model=confirmed_retry.Confirmed()))
    for rule in ("Wide", "Margin", "Cluster", "Quiet"):
        outputs = mixed_wide.replay(rows, check=None if rule == "Wide" else Held(rule))
        false_pairs.verify(retry, outputs, rule)
        yield rule, outputs


def diagnose(rule, frames, outputs, targets):
    """Look up the actual source grid and check eligibility only after replay."""
    model = confirmed_retry.Confirmed()
    check = Held(rule)
    origins = defaultdict(list)
    counts = Counter()
    for i, frame in enumerate(frames):
        row = frame.samples
        shifts = model.shift
        result = model.report(frame.scan, row)
        anchor = check.advance(row, shifts, result, model.reference.anchor)
        if i in targets:
            source, = origins[anchor]
            counts["active_anchor"] += source.down
            if len(outputs[i].report[0]) != 2:
                if pair_shape.measure(row, shifts, anchor) is None:
                    counts["unsupported"] += 1
                else:
                    counts["eligible_miss"] += 1
        origins[row[:140]].append(frame)
    return counts


def score(kind, name, n, frames, start):
    rows = [f.samples for f in frames]
    tap = neighbor_gates.tap(frames, name, n) if kind == "held" else None
    reference = [len(local_peaks(reference_values(start, f))) == 2 for f in frames[live_pairs.RETURN:]]
    targets = set()
    for rule, outputs in variants(rows):
        counts = mixed_wide.measure(kind, name, frames, start, outputs, tap, reference)
        if rule == "Wide":
            base = outputs
            if counts["mixed"]:
                reasons = mixed_wide.diagnose(frames, outputs, reference, targets=targets)
                counts["active_anchor"] = reasons["active_anchor"]
        elif targets:
            counts.update(diagnose(rule, frames, outputs, targets))
        counts.update(neighbor_gates.compare(frames, base, outputs))
        counts["before_return"] = sum(a.report != b.report for a, b in
                                      zip(base[:live_pairs.RETURN], outputs[:live_pairs.RETURN], strict=True))
        counts["targets"] = len(targets)
        counts["recovered"] = sum(len(outputs[i].report[0]) == 2 for i in targets)
        yield rule, counts


def audit(device):
    totals = defaultdict(Counter)
    for kind, name, n, frames, start in neighbor_gates.paired_captures(device):
        for rule, counts in score(kind, name, n, frames, start):
            totals[rule].update(counts)
            if counts["targets"] or counts["changed"]:
                print(device, name, n, rule, dict(+counts))
    for rule, counts in totals.items():
        print(device, "total", rule, dict(+counts))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--noise", action="store_true", help="replay recorded noise and single fingers")
    mode.add_argument("--stress", action="store_true", help="inject synthetic disturbances")
    args = parser.parse_args()
    if args.noise:
        mixed_wide.noise(variants)
    elif args.stress:
        mixed_wide.stress(variants)
    else:
        for device in ("a4", "a4lite"):
            audit(device)
