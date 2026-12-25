"""Experiment 147. Separate missed lift corrections from the residual margin."""

from collections import Counter
from functools import partial
from typing import NamedTuple

from lab import confirm_pairs, pair_shape, recorded_noise, slow_lifts
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.coordinates import NOISE, THRESHOLD
from lab.peaks import NEIGHBORS
from lab.recorded_noise import PREFIX
from lab.single_recovery import Single


RULES = ("Current", "Neighbor", "Full", "Both")


class Correction(Single):
    """Vary only the five-scan lift decision after a startup interruption."""

    def __init__(self, rule):
        # Experiment 148 varies only the post-interruption margin with
        # the Neighbor eligibility check. Keep the named controls intact.
        if type(rule) is int and 0 <= rule <= NOISE:
            self.margin, rule = rule, "Neighbor"
        else:
            self.margin = 0 if rule in ("Full", "Both") else NOISE
        if rule not in RULES:
            raise ValueError("unknown correction rule")
        super().__init__(tuple(range(141)), 16)
        self.rule = rule
        self.solo = set()
        self.shifts = []

    def changes(self):
        proposed = super().changes()
        if not self.paused or self.overflow:
            return proposed
        # A weaker neighbor can complete the initial pair only. Keep the
        # existing next-scan join and the limit of 12 changed electrodes.
        if not self.state and sum(bool(v) for v in proposed) == 1:
            leader = next(c for c, value in enumerate(proposed) if value)
            self.solo.add(leader)
            if self.rule in ("Neighbor", "Both"):
                for c in NEIGHBORS[leader]:
                    samples = [row[c] for row in self.history]
                    low, high = min(samples), max(samples)
                    if -1536 <= low and high <= -(THRESHOLD - NOISE) and high - low <= NOISE:
                        proposed[c] = -high - NOISE
        if self.margin != NOISE:
            proposed = [v + NOISE - self.margin if v else 0 for v in proposed]
        return proposed

    def report(self, scan, samples):
        # Single replaces the shift list after deciding the current report.
        self.shifts.append(self.shift)
        return super().report(scan, samples)


def replay(rows, rule, *, factory=Correction):
    model = factory(rule)
    scans = list(confirm_pairs.proposals(rows, measure=pair_shape.measure, model=model))
    outputs = list(slow_lifts.track(scans, partial(pair_shape.confirm, "Wide")))
    return model, scans, outputs


class Trace(NamedTuple):
    peak: int
    candidates: int
    close: int
    wide: int
    hits: int


def trace(case, model, scans, hits):
    """Check each gate for a single retap beside the simulated bottom finger."""
    levels = []
    candidates = close = wide = 0
    for i, down in enumerate(case.expected, PREFIX):
        if not down:
            continue
        row, shifts = case.rows[i], model.shifts[i]
        levels.append(max(row[c] + shifts[c] for c in range(40, 140)))
        args = scans[i][2]
        if args is not None:
            candidates += 1
            # Test a new join in isolation. An existing ID can continue
            # without passing either check again.
            close += pair_shape.confirm("Close", *args, {}) is not None
            wide += pair_shape.confirm("Wide", *args, {}) is not None
    return Trace(max(levels), candidates, close, wide, hits)


def upper(output):
    return any(slow_lifts.region(p) == "center" for _, p in output.report[0])


def transfers(inputs, *, rules=RULES, run=replay):
    totals = {}
    misses = {}
    for case in inputs:
        runs = {}
        for rule in rules:
            model, scans, outputs = run(case.rows, rule)
            score = recorded_noise.score(case, outputs)
            key = case.device, case.bottom, rule
            counts = totals.setdefault(key, Counter())
            counts.update(score)
            if rule == "Current":
                original = outputs
            if outputs[:PREFIX] != original[:PREFIX]:
                raise ValueError("changed startup reports")
            for i, down in enumerate(case.expected, PREFIX):
                if down:
                    counts["lost"] += upper(original[i]) and not upper(outputs[i])
            if case.device == "a4" and case.bottom and case.source.startswith("return/") and score["holds"]:
                runs[rule] = trace(case, model, scans, score["detected"])
        if runs and not runs["Current"].hits:
            misses[case.donor, case.source] = runs
    return totals, misses


def matched(device, *, rules=RULES, run=replay):
    """Check the original startup and retap together, including uninterrupted trials."""
    for n, (start, frames) in enumerate(list(starts("grid-onsets-" + device))[1::2], 1):
        rows = [f.samples for f in frames]
        ref = [max(reference_values(start, f)[:140]) >= THRESHOLD for f in frames]
        lift = max(i for i in range(PREFIX) if ref[i]) + 1
        for rule in rules:
            model, _, outputs = run(rows, rule)
            if rule == "Current":
                original = outputs
            if outputs[:lift] != original[:lift]:
                raise ValueError("changed a report before lift")
            first = next((f.scan for f, shift in zip(frames, model.shifts, strict=True)
                          if any(shift)), None)
            shifts = {c: v for c, v in enumerate(model.shifts[PREFIX]) if v}
            hits = []
            for i in range(lift, len(frames)):
                points, home, cancel = outputs[i].report
                if home or cancel or len(points) > int(ref[i]):
                    raise ValueError("unexpected activity after lift")
                if ref[i]:
                    hits.append(bool(points))
            yield n, rule, frames[lift].scan, first, model.solo, shifts, sum(hits), len(hits)


def idle(device):
    for _, frames in list(starts("grid-onsets-idle-" + device))[1::2]:
        model, _, outputs = replay([f.samples for f in frames], "Both")
        if model.paused or any(model.shift) or any(o.pulse for o in outputs):
            raise ValueError("unexpected idle activity")
        yield len(outputs)


if __name__ == "__main__":
    for device in ("a4", "a4lite"):
        print(device, "idle", list(idle(device)))
        for row in matched(device):
            print(device, *row)
    totals, misses = transfers(recorded_noise.cases())
    for key, runs in misses.items():
        print("Miss", *key, runs)
    for key, counts in totals.items():
        print(*key, dict(counts))
