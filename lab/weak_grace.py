"""Experiment 171. Give repeated weak rises one scan to reach full support."""

import argparse

from lab import margin_probe, rebound_sequence, rebound_shape, slow_approach
from lab.coordinates import THRESHOLD
from lab.retap_timing import rises


class Grace(rebound_sequence.Repeat):
    """Keep a private fallback for one scan. Never lower the reporting limit."""

    def __init__(self):
        super().__init__()
        self.saved = None

    def accept_repeat(self, anchor, common):
        self.saved = anchor, common
        return False

    def qualifies(self, row, anchor, common):
        if max(row) >= THRESHOLD or self.snapshots.older is not None:
            return False
        peak = max(range(140), key=lambda c: row[c] + self.shift[c])
        if row[peak] + self.shift[peak] < THRESHOLD:
            return False
        # Leave normal admission and the existing snapshot retry alone.
        if slow_approach.supported(row, self.shift, self.reference.anchor, peak):
            return False
        delta = rises(range(140), row[:140], anchor)
        return (any(p == peak and not self.shift[c] and delta[c] >= 24 for p, c in common)
                and slow_approach.supported(row, self.shift, anchor, peak))

    def report(self, scan, samples):
        saved, self.saved = self.saved, None
        self.used = saved is not None and self.qualifies(samples, *saved)
        if self.used:
            self.reference.anchor = saved[0]
        result = super().report(scan, samples)
        if self.used and (not result.screen or result.ordinary or result.home):
            raise ValueError(f"unexpected grace decision on scan {scan}")
        return result


def replay(rows):
    return list(margin_probe.predictions(rows, model=Grace()))


def trials(window):
    yield from rebound_sequence.trials(window)
    for depths in rebound_shape.DEPTHS:
        for label, pulse in (
            ("confirm", (0, 20, 20, 24)),
            ("hold", (0, 20, 20, 24, 24, 24)),
            ("expired", (0, 20, 20, 20, 24)),
        ):
            yield label, depths[0], rebound_shape.rebound(window, depths, "two-step", pulse)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--controls", action="store_true", help="compare all recorded starts")
    mode.add_argument("--disturbances", action="store_true", help="inject returns over idle windows")
    args = parser.parse_args()
    if args.controls:
        for device in ("a4", "a4lite"):
            rebound_sequence.controls(device, candidate=replay)
    elif args.disturbances:
        rebound_sequence.disturbances(candidate=replay, cases=trials)
    else:
        for label, rows, first, cells, witness in rebound_sequence.examples():
            show(label, rows, first, cells, witness)
        flat = [(0,) * 141] * 21
        rows = rebound_shape.rebound(flat, rebound_shape.DEPTHS[1], "two-step", (0, 20, 20, 24))
        show("Delayed 24", rows, 26, (62, 67, 72, 77), 52)


def show(label, rows, first, cells, witness):
    model = Grace()
    print(label, "scan, saved, used, peak, rises, neighbor rise, report, pulse")
    outputs = margin_probe.predictions(rows, model=model)
    for scan, row in enumerate(rows, 17):
        # Show the fallback on its one eligible scan, even if it fails.
        anchor = model.saved[0] if model.saved else model.reference.anchor
        shifts = model.shift
        out = next(outputs)
        if first <= scan <= first + 5:
            delta = rises(range(140), row[:140], anchor)
            print(scan, bool(model.saved), model.used, row[cells[0]] + shifts[cells[0]],
                  tuple(delta[c] for c in cells), delta[witness], out.report, out.pulse)


if __name__ == "__main__":
    main()
