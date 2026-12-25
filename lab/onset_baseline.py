"""Experiment 151. Check the startup baseline on acquisition or after one weak scan."""

import argparse
from collections import Counter
from functools import partial
from itertools import groupby

from lab import confirm_pairs, deferred_margin, margin_sweep, neighbor_baseline, pair_shape
from lab import peak_support, slow_lifts
from lab.coordinates import PITCH, centroid
from lab.peaks import NEIGHBORS, local_peaks
from lab.recorded_noise import PREFIX, cases as transfers
from lab.retap_deficit import Correction, upper
from lab.retap_rises import peak_rises
from lab.retap_timing import rises
from lab.tracking import distance2


RULES = ("Current", 18, "Median24", "Onset", "Grace")


class Gate:
    """Only a nearby point actually reported last scan can waive Median24."""

    def __init__(self, rule):
        self.bounded = rule == "Grace"
        self.previous = {}
        self.weak = set()
        self.blocked = set()
        self.radius2 = 0

    def advance(self, output):
        points = output.report[0]
        self.radius2 = PITCH ** 2 if len(points) == 2 else confirm_pairs.RADIUS2
        self.previous = dict(points)
        self.blocked = self.weak.copy() if self.bounded else set()
        self.weak.clear()

    def claim(self, point):
        # Give the visible or strongest point first choice. A single old
        # point cannot grant continuity to two different peaks.
        near = sorted((distance2(old, point), label) for label, old in self.previous.items())
        if not near or near[0][0] > self.radius2 or (len(near) == 2 and near[0][0] == near[1][0]):
            return False
        return self.previous.pop(near[0][1]) not in self.blocked

    def accept(self, point, raw, shifts, delta, neighbors, minimum=24):
        continuing = self.claim(point)
        if neighbor_baseline.witness("Median24", raw, shifts, delta, neighbors, minimum):
            return True
        if continuing and any(not shifts[c] and delta[c] >= minimum for c in neighbors):
            self.weak.add(point)
            return True
        return False

    def primary(self, limit, raw, shifts, anchor):
        peak, delta = peak_rises(raw, shifts, anchor)
        levels = [raw[c] + shifts[c] for c in range(140)]
        return self.accept(centroid(levels, peak), raw, shifts, delta, NEIGHBORS[peak], limit)

    def recovered(self, raw, shifts, anchor, levels):
        leader, *others = local_peaks(levels)
        points = [centroid(levels, leader)]
        delta = rises(range(140), raw[:140], anchor)
        for peak in others:
            if "Separate" in peak_support.supported(leader, peak, shifts, delta):
                point = centroid(levels, peak)
                if self.accept(point, raw, shifts, delta, NEIGHBORS[peak]):
                    points.append(point)
        return points

    def mixed(self, raw, shifts, anchor):
        shape = pair_shape.measure(raw, shifts, anchor)
        if shape is None:
            return None
        leader, = local_peaks(raw)
        self.claim(centroid(raw, leader))
        peak = shape.candidate
        delta = rises(range(140), raw[:140], anchor)
        return shape if self.accept(peak.point, raw, shifts, delta, peak.support) else None


def replay(rows, rule):
    if rule not in ("Onset", "Grace"):
        return neighbor_baseline.replay(rows, rule)
    gate = Gate(rule)
    model = Correction(18)
    model.reference.neighbor_check = gate.primary
    scans, outputs = [], []

    def record():
        for step in confirm_pairs.proposals(rows, measure=gate.mixed, model=model, recovered=gate.recovered):
            scans.append(step)
            yield step

    # Consume one proposal at a time so a rejected join never arms the gate.
    for output in slow_lifts.track(record(), partial(pair_shape.confirm, "Wide")):
        gate.advance(output)
        outputs.append(output)
    return model, scans, outputs


def columns(rows):
    return {rule: replay(rows, rule)[2] for rule in RULES}


def joins(cases):
    """Which of the two candidates was absent at the first lost pair report?"""
    for case in cases:
        if not case.bottom:
            continue
        _, _, base = replay(case.rows, 18)
        _, scans, guarded = replay(case.rows, "Grace")
        for down, group in groupby(enumerate(case.expected, PREFIX), key=lambda item: item[1]):
            if not down:
                continue
            indices = [i for i, _ in group]
            first = next((i for i in indices if upper(base[i])), None)
            if first is None or upper(guarded[first]):
                continue
            if any(upper(guarded[i]) for i in indices if i < first):
                raise ValueError("unexpected earlier join")
            previous, current = (scans[i][2] is not None for i in (first - 1, first))
            seen = any(upper(guarded[i]) for i in indices)
            yield (*case[:3], first, previous, current, seen)


def burst(rows, duration, bottom=False, *, neighbor=144):
    """Place the two unshifted drops on opposite sides so Wide can admit a join."""
    if not 0 <= duration < 12:
        raise ValueError("need a quiet tail")
    result = list(map(list, neighbor_baseline.inject(rows, neighbor)))
    if neighbor:
        for row in result[1:9]:
            row[77] += 64
            row[52] -= 64
    for row in result[9:9 + duration]:
        row[52] += 24
        row[72] += 24
    if bottom:
        for row in result[9:]:
            row[2] += 300
    return list(map(tuple, result))


def activity(rows, rule, bottom=False):
    """Keep only the false center point and check the simulated bottom finger independently."""
    _, _, outputs = replay(rows, rule)
    lower = None
    active = []
    for i, output in enumerate(outputs):
        points, home, cancel = output.report
        if home != (i == 0) or cancel or (i < 9 and points):
            raise ValueError("unexpected contact before return or changed Home")
        if i < 9:
            continue
        ids = [label for label, p in points if slow_lifts.region(p) == "bottom"]
        if len(ids) != int(bottom) or (lower is not None and ids != lower):
            raise ValueError("bottom finger changed")
        lower = ids
        active.append(len(points) > len(ids))
    return active


def disturbances():
    clear = [(0,) * 141] * 21
    idle = [rows for device in ("a4", "a4lite") for rows in neighbor_baseline.windows(device)]
    for bottom in (False, True):
        for duration in (0, 1, 2):
            flat = burst(clear, duration, bottom)
            # Give even a delayed second finger 1,024 scans to release.
            flat.extend([flat[-1]] * (1024 - (12 - duration)))
            for rule in RULES:
                hits = activity(flat, rule, bottom)
                print("Flat", bottom, duration, rule, "during", sum(hits[:duration]),
                      "after", sum(hits[duration:]), "last", hits[-1])
            for neighbor in (144, 220):
                scores = {rule: Counter() for rule in RULES}
                for window in idle:
                    data = burst(window, duration, bottom, neighbor=neighbor)
                    for rule, totals in scores.items():
                        hits = activity(data, rule, bottom)
                        tail = hits[duration:]
                        totals.update(trials=1, during=any(hits[:duration]), late=any(tail),
                                      full=all(tail), scans=sum(tail))
                for rule, counts in scores.items():
                    print("Idle", bottom, duration, neighbor, rule, dict(counts))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--controls", action="store_true", help="originals, transfers, disturbances and fades")
    mode.add_argument("--quick", action="store_true", help="shortened retap gaps")
    mode.add_argument("--lifts", action="store_true", help="partial lifts and surviving IDs")
    mode.add_argument("--joins", action="store_true", help="audit lost or delayed initial pairs")
    args = parser.parse_args()
    if args.controls:
        deferred_margin.controls(rules=RULES, run=replay, compare=columns)
    elif args.joins:
        for row in joins(transfers()):
            print("Join device, start, source, index, prior, current, seen", *row)
    elif args.quick:
        scores = deferred_margin.quick(deferred_margin.quick_inputs(), rules=RULES, run=replay)
        for key, counts in scores.items():
            print("Quick", *key, dict(counts))
    elif args.lifts:
        margin_sweep.lifted_pairs(model_columns=columns, rules=RULES)
    else:
        disturbances()
