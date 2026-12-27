"""Experiment 170. Require repeat support on the same electrodes for a weak onset."""

import argparse
from collections import Counter

from lab import (confirmed_retry, margin_probe, neighbor_gates, onset_baseline, peak_support,
                 rebound_shape, rise_tracking, short_taps)
from lab.baseline import starts
from lab.coordinates import THRESHOLD
from lab.peaks import NEIGHBORS
from lab.retap_rises import peak_rises
from lab.retap_timing import rises
from lab.snapshot_support import Decision


class Repeat(confirmed_retry.Confirmed):
    """Use only the existing one-scan grace period after a rejected full rise."""

    def __init__(self):
        super().__init__()
        self.reference.neighbor_check = self.neighbor
        self.weak = set()

    def report(self, scan, samples):
        self.previous, self.weak = self.weak, set()
        self.repeated = False
        self.home = samples[140] + self.shift[140] >= THRESHOLD
        return super().report(scan, samples)

    def neighbor(self, limit, raw, shifts, anchor):
        # Reference.step calls this only after the joint rise test passes.
        peak, delta = peak_rises(raw, shifts, anchor)
        near = [c for c in NEIGHBORS[peak] if not shifts[c]]
        if any(delta[c] >= limit for c in near):
            return True
        if self.home or self.reference.active or self.decision == Decision.OLDER:
            return False
        weak = {(peak, c) for c in near if delta[c] >= 20}
        if self.reference.pending:
            common = weak & self.previous
            if common:
                self.repeated = self.accept_repeat(anchor, common)
        else:
            self.weak = weak
        return self.repeated

    def accept_repeat(self, anchor, common):
        return True

    def recover(self, raw, shifts, anchor, levels):
        # Only the confirmed leader gets the exception. Secondary peaks still need 24.
        return peak_support.choices(raw, shifts, anchor, levels,
                                    leader_limit=20 if self.repeated else 24)["Separate"]


def replay(rows):
    model = Repeat()
    return list(rise_tracking.predictions(rows, model=model, recovered_points=model.recover))


def trials(window):
    yield from rebound_shape.trials(window)
    for depths in rebound_shape.DEPTHS:
        for label, pulse in (("single", (0, 20)), ("double", (0, 20, 20)),
                             ("sustained", (0,) + (20,) * 6), ("late", (0, 0, 20, 20))):
            yield label, depths[0], rebound_shape.rebound(window, depths, "two-step", pulse)


def presses(outputs, *, four=True):
    if four and {c for c, v in enumerate(outputs[8].shifts) if v} != set(neighbor_gates.DROP_CELLS):
        raise ValueError("missing four corrections")
    if any(home != (i == 0) or cancel or (i < 9 and points)
           for i, (points, home, cancel) in enumerate(o.report for o in outputs)):
        raise ValueError("unexpected report during disturbance")
    return {i for i, o in enumerate(outputs[9:]) if o.report[0]}


def sweep(windows, *, candidate=replay, cases=trials):
    totals = {}
    for _, _, window in windows:
        for timing, _, rows in cases(window):
            original = list(margin_probe.predictions(rows, model=confirmed_retry.Confirmed()))
            result = candidate(rows)
            before, after = presses(original), presses(result)
            for outputs in (original, result):
                if outputs[-1].pulse:
                    raise ValueError("missing quiet tail after injected return")
            c = totals.setdefault(timing, Counter())
            c.update(trials=1, before=bool(before), after=bool(after),
                     new=bool(after and not before), extra=len(after - before),
                     lost=len(before - after), extended=bool(before and after and max(after) > max(before)),
                     pulse_diff=sum(a.pulse != b.pulse for a, b in zip(original, result, strict=True)),
                     changed_points=sum(original[i + 9].report != result[i + 9].report for i in before & after))
    return totals


def disturbances(*, candidate=replay, cases=trials):
    flat = [(0,) * 141] * 21
    for depth in (144, 220):
        rows = onset_baseline.burst(flat, 1, neighbor=depth)
        print("Original", depth, [len(presses(out, four=False))
                                 for out in (list(confirmed_retry.predictions(rows)), candidate(rows))])
    for timing, counts in sweep(rebound_shape.idle(), candidate=candidate, cases=cases).items():
        print(timing, dict(counts))


def controls(device, *, candidate=replay):
    totals = Counter()
    for kind, name, n, frames in neighbor_gates.captures(device):
        rows = [f.samples for f in frames]
        before = list(confirmed_retry.predictions(rows))
        after = candidate(rows)
        window = neighbor_gates.tap(frames, name, n) if kind == "held" else None
        for label, outputs in (("before", before), ("after", after)):
            counts = neighbor_gates.measure(frames, outputs, window)
            if kind == "idle" and counts["pulses"]:
                raise ValueError(f"idle activity on {name}/{n}")
            totals.update({(label, key): value for key, value in counts.items()})
        totals[kind] += 1
        diff = neighbor_gates.compare(frames, before, after)
        if diff:
            print(device, name, n, dict(diff))
            for f, a, b in zip(frames, before, after, strict=True):
                if (a.report, a.pulse) != (b.report, b.pulse):
                    print(f.scan, a.report, a.pulse, b.report, b.pulse)
            if window:
                left, right, a, b = window
                print("Tap", [short_taps.score(out[left:right], a, b) for out in (before, after)])
    print(device, dict(totals))


def sequence(rows, first, cells, witness, *, model=None):
    """Follow fixed electrodes using the reference in effect before each decision."""
    if model is None:
        model = confirmed_retry.Confirmed()
    for scan, row in enumerate(rows, 17):
        shifts, anchor = model.shift, model.reference.anchor
        model.report(scan, row)
        if first <= scan < first + 4:
            delta = rises(range(140), row[:140], anchor)
            yield (scan, row[cells[0]] + shifts[cells[0]], tuple(row[c] for c in cells),
                   tuple(delta[c] for c in cells), delta[witness])
        if scan == first + 3:
            return


def examples():
    _, frames = list(starts("retry-lifts-a4lite"))[3]
    yield "Lite tap", [f.samples for f in frames], 552, (72, 62, 77, 67), 82
    flat = [(0,) * 141] * 21
    rows = rebound_shape.rebound(flat, rebound_shape.DEPTHS[1], "two-step", (0, 20, 20))
    yield "Flat two-step", rows, 26, (62, 67, 72, 77), 52


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--controls", action="store_true", help="compare all recorded starts")
    mode.add_argument("--disturbances", action="store_true", help="inject rebounds over idle recordings")
    args = parser.parse_args()
    if args.controls:
        for device in ("a4", "a4lite"):
            controls(device)
    elif args.disturbances:
        disturbances()
    else:
        for label, rows, first, cells, witness in examples():
            print(label, "cells", cells, "uncorrected neighbor", witness)
            for model in (confirmed_retry.Confirmed(), Repeat()):
                print(type(model).__name__, "scan, peak, raw, rises, neighbor rise")
                for step in sequence(rows, first, cells, witness, model=model):
                    print(*step)


if __name__ == "__main__":
    main()
