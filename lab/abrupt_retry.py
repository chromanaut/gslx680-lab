"""Experiment 179. Try the existing quiet snapshot on abrupt corrected crossings."""

import argparse
from collections import Counter, deque

from lab import (margin_probe, neighbor_gates, reference_age, reference_cost, reference_retry,
                 slow_approach, weak_grace)
from lab.baseline import starts
from lab.confirmed_retry import Confirmed
from lab.coordinates import THRESHOLD
from lab.live_pairs import RETURN
from lab.snapshot_support import Decision


class Abrupt(reference_cost.Snapshots):
    """Freeze the same source for a direct jump as for a gradual approach."""

    def __init__(self):
        super().__init__(3, 0, 6)

    def collect(self, row, shifts):
        full = shifts == self.shifts and len(self.quiet) == self.quiet.maxlen
        source = self.quiet[0] if full else None
        peak = super().collect(row, shifts)
        if source is None or self.older is not None or max(row) >= THRESHOLD:
            return peak
        k = max(range(140), key=lambda c: row[c] + shifts[c])
        if shifts[k] and row[k] + shifts[k] >= THRESHOLD:
            # The ordinary collector cleared the quiet window on this jump.
            self.older = source
            self.age += 1
            return k
        return peak


def candidate():
    model = Confirmed()
    model.snapshots = Abrupt()
    return model


def cases():
    for name, indices in (("retry-holds", (1, 2, 3, 4)), ("retry-lifts", (1, 2)),
                          ("slow-pairs", (2,)), ("gentle-control", (1,))):
        runs = list(starts(name + "-a4lite"))[1::2]
        for n in indices:
            _, frames = runs[n - 1]
            yield f"{name}/{n}", frames


def replay(rows, model):
    return list(margin_probe.predictions(rows, model=model))


def paired_captures(device):
    yield from neighbor_gates.paired_captures(device)
    if device == "a4lite":
        for kind, name in (("idle", "retry-holds-idle"), ("held", "retry-holds")):
            for n, (start, frames) in enumerate(list(starts(name + "-a4lite"))[1::2], 1):
                yield kind, name, n, frames, start


def recordings(device):
    for kind, name, n, frames, _ in paired_captures(device):
        yield kind, name, n, frames


def audit():
    counts = Counter()
    for device in ("a4", "a4lite"):
        for kind, name, n, frames in recordings(device):
            rows = [f.samples for f in frames]
            old, new = replay(rows, Confirmed()), replay(rows, candidate())
            for outputs in (old, new):
                reference_age.audit(frames, outputs)
                if kind == "idle" and any(o.pulse for o in outputs):
                    raise ValueError("unexpected idle activity")
            diff = neighbor_gates.compare(frames, old, new)
            counts.update(starts=1, scans=len(frames), changes=bool(diff))
            counts.update(diff)
            if diff:
                print(device, name, n, dict(diff))
    print("Recordings", dict(counts))


def windows(extra):
    """Keep the original return samples. Longer drops need an earlier contiguous prefix."""
    for device in ("a4", "a4lite"):
        for n, (_, frames) in enumerate(list(starts("grid-onsets-idle-" + device))[1::2], 1):
            for i in range(0, len(frames) - 20, 21):
                if i >= extra:
                    yield device, n, i, [f.samples for f in frames[i - extra:i + 21]]


def disturbances(window):
    """Move the synthetic Home pulse earlier and extend the same four drops."""
    tail = window[-21:]
    for timing, depth, rows in weak_grace.trials(tail):
        if len(window) > 21:
            extra = len(window) - 21
            drops = [tail[1][c] - rows[1][c] for c in neighbor_gates.DROP_CELLS]
            prefix = neighbor_gates.disturbance(window[:9], (), depths=drops)
            for sample in window[9:extra + 9]:
                row = list(sample)
                for c, amount in zip(neighbor_gates.DROP_CELLS, drops, strict=True):
                    row[c] -= amount
                prefix.append(tuple(row))
            rows = prefix + rows[9:]
        yield timing, depth, rows


def presses(outputs):
    first = len(outputs) - 12
    if {c for c, v in enumerate(outputs[first - 1].shifts) if v} != set(neighbor_gates.DROP_CELLS):
        raise ValueError("missing corrections before rebound")
    if any(home != (i == 0) or cancel or (i < first and points)
           for i, (points, home, cancel) in enumerate(o.report for o in outputs)):
        raise ValueError("unexpected activity before rebound or Home change")
    return {i for i, o in enumerate(outputs[first:]) if o.report[0]}


def stress(extra):
    counts = Counter()
    for device, n, i, window in windows(extra):
        for timing, depth, rows in disturbances(window):
            before, after = (presses(replay(rows, m)) for m in (Confirmed(), candidate()))
            if after and not before and not counts["new"]:
                print("First new press", device, n, i, timing, depth, sorted(after))
            counts.update(trials=1, before=bool(before), after=bool(after),
                          new=bool(after and not before), extra=len(after - before),
                          lost=len(before - after), removed=bool(before and not after))
    print("Drop length", 8 + extra, dict(counts))


def decisions(rows):
    """Show both references before a successful retry can replace the current one."""
    model = candidate()
    for scan, row in enumerate(rows, 17):
        shifts, anchor = model.shift, model.reference.anchor
        model.report(scan, row)
        if model.decision != Decision.SKIP:
            history = model.snapshots
            yield (scan, model.decision, scan - history.age,
                   reference_age.support(row, shifts, anchor),
                   reference_age.support(row, shifts, history.older))


def alternatives(rows, jump):
    """Which quiet scans could support the jump and the next scan? Ignore storage only."""
    history = Confirmed()
    quiet = deque(maxlen=history.snapshots.limit)
    for scan, row in enumerate(rows[:jump - 17], 17):
        shifts = history.shift
        history.report(scan, row)
        if (not history.paused or not any(shifts[:140]) or shifts != history.shift
                or max(row) >= THRESHOLD
                or max(v + s for v, s in zip(row[:140], shifts[:140], strict=True)) >= slow_approach.LIMIT):
            quiet.clear()
        else:
            quiet.append((scan, row[:140]))

    def passes(row, anchor):
        shifts = history.shift
        k = max(range(140), key=lambda c: row[c] + shifts[c])
        return (max(row) < THRESHOLD and row[k] + shifts[k] >= THRESHOLD
                and slow_approach.supported(row, shifts, anchor, k))

    first, second = rows[jump - 17:jump - 15]
    return [scan for scan, anchor in reversed(quiet) if passes(first, anchor) and passes(second, anchor)]


def show():
    for name, frames in cases():
        rows = [f.samples for f in frames]
        old, new = (replay(rows, m) for m in (Confirmed(), candidate()))
        print(name)
        for label, outputs in (("Confirmed", old), ("Abrupt", new)):
            print(label, reference_retry.spans(frames, outputs),
                  sum(len(o.report[0]) == 2 for o in outputs[RETURN:]), "pairs")
        trace = [d for d in decisions(rows) if d[0] >= frames[RETURN].scan]
        for i, (scan, decision, source, current, frozen) in enumerate(trace):
            if i == 0 or decision != Decision.REJECT:
                print(scan, decision.name, "source", source, "current", current, "older", frozen)
        if trace:
            jump = trace[0][0]
            sources = alternatives(rows, jump)
            if sources:
                print("Diagnostic only, two-scan support at", jump, "from", sources)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--audit", action="store_true", help="compare all recorded starts")
    group.add_argument("--stress", action="store_true", help="inject short and prolonged drops")
    args = parser.parse_args()
    if args.audit:
        audit()
    elif args.stress:
        for extra in (0, 12):
            stress(extra)
    else:
        show()
