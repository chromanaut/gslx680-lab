"""Experiment 176. Measure the shape of an initial recovered touch."""

import argparse
from collections import Counter, defaultdict
from typing import NamedTuple

from lab import (confirmed_retry, margin_probe, mixed_arrival, mixed_traces, neighbor_gates,
                 onset_baseline, rebound_sequence, rebound_shape, recorded_noise, recovery_audit,
                 weak_grace)
from lab.coordinates import NOISE
from lab.peaks import NEIGHBORS
from lab.retap_timing import rises


class Shape(NamedTuple):
    levels: tuple[int, ...]
    independent: float

    @property
    def spread(self):
        return self.levels[0] - self.levels[-1]


def measure(row, shifts, anchor):
    """Use the corrections applied on this scan and the accepted rise reference."""
    levels = [v + s for v, s in zip(row[:140], shifts[:140], strict=True)]
    peak = levels.index(max(levels))
    near = NEIGHBORS[peak]
    top = sorted((levels[c] for c in near), reverse=True)[:3]
    delta = rises(range(140), row[:140], anchor)
    return Shape((levels[peak], *top), max(delta[c] for c in near if not shifts[c]))


class Onset(confirmed_retry.Confirmed):
    """Gate publication only. Leave the underlying correction and retry history intact."""

    def __init__(self, minimum):
        super().__init__()
        self.minimum = minimum
        self.visible = False
        self.starts = {}

    def report(self, scan, samples):
        shifts = self.shift
        result = super().report(scan, samples)
        if result.screen and not result.ordinary and not self.visible:
            shape = measure(samples, shifts, self.reference.anchor)
            self.starts[scan] = shape
            if shape.spread < self.minimum:
                return result._replace(screen=False, position=None)
        self.visible = result.screen
        return result


def replay(rows):
    return list(margin_probe.predictions(rows, model=Onset(NOISE)))


def variants(rows):
    yield "Retry", list(margin_probe.predictions(rows, model=confirmed_retry.Confirmed()))
    yield "Spread", replay(rows)


def prefixes():
    """Keep each distinct input through the premature press, before the bottom finger."""
    seen = Counter()
    for _, rows, start, _ in mixed_arrival.extended(24, False):
        seen[tuple(rows[:start])] += 1
    for rows, copies in seen.items():
        outputs = list(margin_probe.predictions(rows, model=confirmed_retry.Confirmed()))
        early = [i for i in range(mixed_traces.PREFIX, len(rows)) if outputs[i].pulse]
        if early:
            if early != [len(rows) - 1] or not outputs[-1].extra:
                raise ValueError("unexpected early report")
            yield rows, copies


def vary(rows, spread, drift, witness):
    """Tilt only the final four-cell plateau. Apply common drift to the entire screen."""
    row = [v + drift for v in rows[-1]]
    row[140] = rows[-1][140]
    for i, cell in enumerate(neighbor_gates.DROP_CELLS):
        row[cell] -= spread * i // 3
    row[52] = witness + drift
    return (*rows[:-1], tuple(row))


def profiles():
    totals = defaultdict(Counter)
    for rows, copies in prefixes():
        model = Onset(0)
        list(margin_probe.predictions(rows, model=model))
        print("early", len(rows), copies, model.starts)
        for spread in (0, 1, 16, 32, 63, 64, 65, 96):
            for drift in (-16, 0, 16):
                for witness in (23, 24, 25):
                    case = vary(rows, spread, drift, witness)
                    counts = totals[spread, witness]
                    counts["trials"] += 1
                    for rule, outputs in variants(case):
                        counts[rule] += bool(outputs[-1].report[0])
    print("Spread, neighbor rise and counts across six inputs and three drift levels")
    for key, counts in totals.items():
        print(*key, dict(counts))
    for depth in (144, 220):
        rows = onset_baseline.burst([(0,) * 141] * 21, 1, neighbor=depth)
        model = Onset(NOISE)
        out = list(margin_probe.predictions(rows, model=model))
        print("flat", depth, model.starts, len(rebound_sequence.presses(out, four=False)))


def audit(device):
    print("Device, recording, round, scan, reference down, corrected levels and independent rise, spread")
    totals = Counter()
    for kind, name, n, frames, start in neighbor_gates.paired_captures(device):
        rows = [f.samples for f in frames]
        model = Onset(0)
        before = list(margin_probe.predictions(rows, model=model))
        after = replay(rows)
        tap = neighbor_gates.tap(frames, name, n) if kind == "held" else None
        counts = recovery_audit.measure(name, start, frames, after, tap)
        if kind == "idle" and counts["pulses"]:
            raise ValueError("idle activity")
        counts.update(neighbor_gates.compare(frames, before, after))
        counts.update(starts=1, onsets=len(model.starts), scans=len(rows))
        totals.update(counts)
        for scan, shape in model.starts.items():
            print(device, name, n, scan, frames[scan - 17].down, shape, shape.spread)
        if counts["changed"] or counts["split_holds"]:
            print(device, name, n, dict(+counts))
    print(device, "total", dict(+totals))


def noise():
    totals = defaultdict(Counter)
    for case in recorded_noise.cases():
        outputs = dict(variants(case.rows))
        before, after = outputs["Retry"], outputs["Spread"]
        counts = recorded_noise.score(case, after)
        counts["changed"] = sum((a.report, a.pulse) != (b.report, b.pulse)
                                for a, b in zip(before, after, strict=True))
        totals[case.device, case.bottom].update(counts)
    for key, counts in totals.items():
        print(*key, dict(counts))


def disturbances():
    totals = rebound_sequence.sweep(rebound_shape.idle(), candidate=replay, cases=weak_grace.trials)
    for key, counts in totals.items():
        print(key, dict(counts))
    print("total", dict(sum(totals.values(), Counter())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--profiles", action="store_true", help="tilt the six premature inputs and replay flat holds")
    mode.add_argument("--noise", action="store_true", help="replay recorded controls")
    mode.add_argument("--disturbances", action="store_true", help="repeat Experiment 171")
    mode.add_argument("--stress", action="store_true", help="repeat Experiment 175")
    args = parser.parse_args()
    if args.profiles:
        profiles()
    elif args.noise:
        noise()
    elif args.disturbances:
        disturbances()
    elif args.stress:
        mixed_arrival.stress(model=variants)
    else:
        for device in ("a4", "a4lite"):
            audit(device)
