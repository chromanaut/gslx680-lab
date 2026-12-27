"""Experiment 168. Separate the unshifted neighbor test at onset and during contact."""

import argparse
from collections import Counter

from lab import (confirmed_retry, live_pairs, neighbor_baseline, onset_baseline, peak_support,
                 reference_age, rise_tracking, short_taps, slow_lifts)
from lab.baseline import starts
from lab.peaks import NEIGHBORS
from lab.retap_neighbor_rise import qualifies


RULES = ((24, 24), (20, 24), (24, 16), (20, 16))


class Gates(confirmed_retry.Confirmed):
    """Only a visible, recovered leader can qualify its neighborhood on the next scan."""

    def __init__(self, onset, continuation):
        super().__init__()
        self.onset = onset
        self.continuation = continuation
        self.previous = None
        self.reference.neighbor_check = self.neighbor

    def neighbor(self, _limit, raw, shifts, anchor):
        return qualifies(self.leader_limit, raw, shifts, anchor)

    def report(self, scan, samples):
        self.leader_limit = self.onset
        if self.previous is not None:
            peak = max(range(140), key=lambda c: samples[c] + self.shift[c])
            if peak == self.previous or peak in NEIGHBORS[self.previous]:
                self.leader_limit = self.continuation
        return super().report(scan, samples)

    def recover(self, raw, shifts, anchor, levels):
        # Recheck the leader with this scan's limit. Secondary peaks still
        # need the original 24-count rise and separate support.
        self.leader = max(range(140), key=levels.__getitem__)
        return peak_support.choices(raw, shifts, anchor, levels, leader_limit=self.leader_limit)["Separate"]


def replay(rows, rule):
    model = Gates(*rule)
    outputs = []
    for out in rise_tracking.predictions(rows, model=model, recovered_points=model.recover):
        model.previous = model.leader if out.extra and out.report[0] else None
        outputs.append(out)
    return outputs


def paired_captures(device):
    yield from reference_age.paired_captures(device)
    if device == "a4lite":
        for kind, name in (("idle", "retry-idle"), ("held", "retry-lifts")):
            for n, (start, frames) in enumerate(list(starts(name + "-a4lite"))[1::2], 1):
                yield kind, name, n, frames, start


def captures(device):
    for kind, name, n, frames, _ in paired_captures(device):
        yield kind, name, n, frames


def tap(frames, name, n):
    if (name, n) == ("retry-lifts", 2):
        window = live_pairs.RETURN, None
    else:
        window = short_taps.tap_window(name, n)
    if window:
        left, right = window
        (a, b), = [(i, j) for i, j in short_taps.intervals(frames)
                   if i >= left and (right is None or j <= right)]
        return left, right, a - left, b - left


def recent():
    runs = list(starts("retry-lifts-a4lite"))[1::2]
    for label, (start, frames) in zip(live_pairs.LIFT_ROUNDS["retry-lifts"], runs, strict=True):
        rows = [f.samples for f in frames]
        for rule in RULES:
            outputs = replay(rows, rule)
            reports = [slow_lifts.Output(o.report, o.pulse, False) for o in outputs]
            c = slow_lifts.score(start, frames, reports)
            mixed = live_pairs.compare(start, frames, outputs)["mixed"]
            print(label, rule, f"center {c['center'] - c['center_miss']}/{c['center']} in {c['center_runs']} runs, "
                  f"pairs {c['both']}/{c['pairs']}, {mixed} mixed misses, "
                  f"{c['release']} releases, {c['switch']} ID switches, "
                  f"{c['extra']} extra points")


DROP_CELLS = (62, 67, 72, 77)


def disturbance(rows, pulse, *, depths=(320, 280, 260, 240)):
    """Vary one unshifted neighbor while all four larger drops receive corrections."""
    data = [list(row) for row in rows]
    data[0][140] += 300
    for row in data[1:9]:
        for channel, depth in zip(DROP_CELLS, depths, strict=True):
            row[channel] -= depth
    for row, level in zip(data[9:], pulse):
        row[52] += level
    return list(map(tuple, data))


def false_contacts(rows, rule, *, four=False):
    out = replay(rows, rule)
    if four and {c for c, offset in enumerate(out[8].shifts) if offset} != set(DROP_CELLS):
        raise ValueError("expected four corrected cells before the disturbance")
    if any(home != (i == 0) or cancel or (i < 9 and points)
           for i, (points, home, cancel) in enumerate(f.report for f in out)):
        raise ValueError("unexpected report during injected drop")
    return {i for i, f in enumerate(out[9:]) if f.report[0]}


def stress(windows, pulse, *, depth=None):
    totals = {rule: Counter() for rule in RULES}
    for window in windows:
        rows = (disturbance(window, pulse) if depth is None else
                onset_baseline.burst(window, len(pulse), neighbor=depth))
        hits = {rule: false_contacts(rows, rule, four=depth is None) for rule in RULES}
        old = hits[RULES[0]]
        for rule, active in hits.items():
            totals[rule].update(any=bool(active), new=bool(active and not old),
                                longer=bool(old and active and max(active) > max(old)),
                                extra=len(active - old), late=any(i >= len(pulse) for i in active))
    return totals


def disturbances():
    flat = [(0,) * 141] * 21
    for depth in (144, 220):
        rows = onset_baseline.burst(flat, 1, neighbor=depth)
        print("Original false hold", depth, [len(false_contacts(rows, rule)) for rule in RULES])
    windows = [rows for d in ("a4", "a4lite") for rows in neighbor_baseline.windows(d)]
    for depth in (None, 144, 220):
        pulses = ((), (20,), (24,), (24, 20), (24, 24)) if depth is None else ((), (24,), (24, 24))
        for pulse in pulses:
            for rule, counts in stress(windows, pulse, depth=depth).items():
                print("Injected", depth or "four", pulse, len(windows), rule, dict(counts))


def measure(frames, outputs, window):
    counts = reference_age.audit(frames, outputs)
    counts["pulses"] = sum(o.pulse for o in outputs)
    counts["pairs"] = sum(len(o.report[0]) == 2 for o in outputs)
    last = max((i for i, f in enumerate(frames) if f.down), default=-1)
    counts["late"] = sum(bool(o.report[0]) for o in outputs[last + 1:])
    if window:
        left, right, a, b = window
        result = short_taps.score(outputs[left:right], a, b)
        counts.update(taps=1, hits=bool(result.hits), split=result.runs > 1,
                      early_tap=bool(result.early), late_tap=bool(result.late))
    return counts


def compare(frames, old, new):
    counts = Counter()
    for f, a, b in zip(frames, old, new, strict=True):
        if (a.report, a.pulse) == (b.report, b.pulse):
            continue
        p, q = a.report[0], b.report[0]
        counts["changed"] += 1
        counts["pulse_diff"] += a.pulse != b.pulse
        counts["added"] += not p and bool(q)
        counts["added_clear"] += not p and bool(q) and not f.down
        counts["lost"] += bool(p) and not q
        counts["pair_gain"] += len(p) < 2 and len(q) == 2
        counts["pair_loss"] += len(q) < 2 and len(p) == 2
        before = {point: label for label, point in p}
        counts["relabel"] += sum(point in before and before[point] != label for label, point in q)
    return +counts


def controls(device):
    totals = {rule: Counter() for rule in RULES}
    for kind, name, n, frames in captures(device):
        rows = [f.samples for f in frames]
        original = list(confirmed_retry.predictions(rows))
        window = tap(frames, name, n) if kind == "held" else None
        for rule, counts in totals.items():
            out = replay(rows, rule)
            if rule == RULES[0] and original != out:
                raise ValueError(f"control mismatch on {name}/{n}")
            metrics = measure(frames, out, window)
            if kind == "idle" and metrics["pulses"]:
                raise ValueError(f"idle activity on {name}/{n}")
            counts[kind] += 1
            counts.update(metrics)
            diff = compare(frames, original, out)
            if diff:
                print(device, name, n, rule, dict(diff))
                counts["changed_starts"] += 1
                counts.update(diff)
    for rule, counts in totals.items():
        print(device, rule, dict(counts))
    return totals


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--controls", choices=("a4", "a4lite", "both"))
    mode.add_argument("--disturbances", action="store_true")
    args = parser.parse_args()
    if args.controls:
        for device in ("a4", "a4lite") if args.controls == "both" else (args.controls,):
            controls(device)
    elif args.disturbances:
        disturbances()
    else:
        recent()
