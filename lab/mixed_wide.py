"""Experiment 173. Recover a corrected second peak alongside a visible raw point."""

import argparse
from collections import Counter, defaultdict
from functools import partial
from itertools import groupby

from lab import (confirmed_retry, false_pairs, live_pairs, margin_probe, neighbor_gates,
                 pair_shape, peak_support, recorded_noise, recovery_audit, rise_tracking)
from lab.centered_retaps import reference_values
from lab.peaks import local_peaks


class Wide:
    """Only the immediately preceding scan can confirm a new second finger."""

    def __init__(self):
        self.prior = self.current = None

    def advance(self, _row, _shifts, _result, anchor):
        # Called even on quiet scans, ordinary pairs and corrected-only returns.
        self.prior, self.current = self.current, None
        return anchor

    def point(self, raw, shifts, anchor, previous):
        self.current = pair_shape.measure(raw, shifts, anchor)
        if self.current is not None:
            return pair_shape.confirm("Wide", self.current, self.prior, previous)


def replay(rows, *, check=None):
    if check is None:
        check = Wide()
    return list(rise_tracking.predictions(
        rows, model=confirmed_retry.Confirmed(), recovered_points=partial(peak_support.select, "Separate"),
        mixed_reference=check.advance, mixed_point=check.point, track_pair=True))


def compare(rows):
    before = list(margin_probe.predictions(rows, model=confirmed_retry.Confirmed()))
    after = replay(rows)
    false_pairs.verify(before, after, "Wide")
    return before, after


def variants(rows):
    yield from zip(("Retry", "Wide"), compare(rows), strict=True)


def noise(model=variants):
    totals = defaultdict(Counter)
    for case in recorded_noise.cases():
        for rule, outputs in model(case.rows):
            counts = recorded_noise.score(case, outputs)
            totals[case.device, case.bottom, rule].update(counts)
    for key, counts in totals.items():
        print(*key, dict(counts))


def stress(model=variants):
    for key, counts in false_pairs.stress(cases=pair_shape.challenges, model=model).items():
        print(*key, dict(counts))


def timing(reference, reported):
    """Count missing pair scans at each end and between hits in each reference span."""
    if len(reference) != len(reported):
        raise ValueError("reference and report lengths differ")
    counts = Counter()
    for active, indices in groupby(range(len(reference)), key=reference.__getitem__):
        span = list(indices)
        hits = [i for i in span if reported[i]]
        if not active:
            counts["outside"] += len(hits)
            continue
        counts["joins"] += 1
        if not hits:
            counts["missed_joins"] += 1
            counts["missed_scans"] += len(span)
            continue
        join, early = hits[0] - span[0], span[-1] - hits[-1]
        counts.update(delayed=join > 0, delay=join, early_lifts=early > 0, early=early,
                      pair_gaps=hits[-1] - hits[0] + 1 - len(hits))
        end = span[-1] + 1
        counts["late_lifts"] += end < len(reported) and reported[end]
    return counts


def diagnose(frames, outputs, reference, *, targets=None):
    """Inspect remaining mixed misses without feeding the cue or reference into tracking."""
    counts = Counter()
    model = confirmed_retry.Confirmed()
    clear = frames[live_pairs.RETURN - 1].samples[:140]
    origins = defaultdict(list)
    for i, (frame, out) in enumerate(zip(frames, outputs, strict=True)):
        row = frame.samples
        origins[row[:140]].append(frame)
        shifts = model.shift
        model.report(i + 17, row)
        if i < live_pairs.RETURN or not reference[i - live_pairs.RETURN]:
            continue
        if out.extra or len(out.report[0]) != 1 or len(local_peaks(row)) != 1:
            continue
        levels = [v + s for v, s in zip(row, shifts, strict=True)]
        if len(local_peaks(levels)) != 2:
            continue
        if pair_shape.measure(row, shifts, model.reference.anchor) is not None:
            counts["eligible"] += 1
        elif pair_shape.measure(row, shifts, clear) is not None:
            # Match all 140 readings to a unique earlier scan. Score its
            # contact state with the independent, untouched calibration.
            source, = origins[model.reference.anchor]
            if targets is not None:
                targets.add(i)
            counts["cue_only"] += 1
            counts["active_anchor"] += source.down
        else:
            counts["neither"] += 1
    return counts


def measure(kind, name, frames, start, outputs, tap, reference):
    counts = recovery_audit.measure(name, start, frames, outputs, tap)
    if kind == "idle" and counts["pulses"]:
        raise ValueError("activity in an idle start")
    paired = [len(o.report[0]) == 2 for o in outputs[live_pairs.RETURN:]]
    counts.update(timing(reference, paired))
    counts.update(starts=1, scans=len(frames))
    return counts


def score(kind, name, n, frames, start):
    rows = [f.samples for f in frames]
    before, after = compare(rows)
    tap = neighbor_gates.tap(frames, name, n) if kind == "held" else None
    reference = [len(local_peaks(reference_values(start, f))) == 2 for f in frames[live_pairs.RETURN:]]
    metrics = []
    for outputs in (before, after):
        metrics.append(measure(kind, name, frames, start, outputs, tap, reference))
    if metrics[1]["mixed"]:
        if frames[live_pairs.RETURN - 1].down:
            raise ValueError("expected a clear screen immediately before the cue")
        reasons = diagnose(frames, after, reference)
        if reasons["eligible"] + reasons["cue_only"] + reasons["neither"] != metrics[1]["mixed"]:
            raise ValueError("incomplete mixed-pair diagnosis")
        metrics[1].update(reasons)
    diff = neighbor_gates.compare(frames, before, after)
    diff["before_return"] = sum(a.report != b.report for a, b in
                                zip(before[:live_pairs.RETURN], after[:live_pairs.RETURN], strict=True))
    return metrics[0], metrics[1], diff


def audit(device):
    totals = Counter(), Counter(), Counter()
    for kind, name, n, frames, start in neighbor_gates.paired_captures(device):
        results = score(kind, name, n, frames, start)
        for total, counts in zip(totals, results, strict=True):
            total.update(counts)
        if results[0]["pair_scans"] or results[2]["changed"]:
            print(device, name, n, *(dict(+c) for c in results))
    for label, counts in zip(("Retry", "Wide", "change"), totals, strict=True):
        print(device, "total", label, dict(+counts))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--noise", action="store_true", help="rebase the recorded noise and single-finger controls")
    mode.add_argument("--stress", action="store_true", help="inject synthetic disturbances")
    args = parser.parse_args()
    if args.noise:
        noise()
    elif args.stress:
        stress()
    else:
        for device in ("a4", "a4lite"):
            audit(device)
