"""Experiment 165. Follow the clear reference through eight approach scans."""

from collections import Counter

from lab import margin_probe, reference_age, reference_window, short_taps, slow_approach, snapshot_support
from lab.distant_probe import grid
from lab.retap_deficit import Correction
from lab.rise_probe import proposal


class Wait(Correction):
    """Expose the Wait rule to the controller report and reference verifiers."""

    def __init__(self):
        super().__init__(18)
        self.age = 0

    def report(self, scan, samples):
        ref = self.reference
        anchor, active, shifts = ref.anchor, ref.active, self.shift
        result = super().report(scan, samples)
        if (self.paused and anchor is not None and any(shifts[:140]) and not active
                and not result.screen and not ref.pending and self.age < 8
                and slow_approach.approaching(samples, shifts, anchor, self.age)):
            ref.anchor = anchor
            self.age += 1
        else:
            self.age = 0
        return result


def predictions(rows):
    """Check full controller expectations against the original Wait replay."""
    original = reference_age.replay(rows, 0)
    candidate = margin_probe.predictions(rows, model=Wait())
    for scan, (frame, old) in enumerate(zip(candidate, original, strict=True), 17):
        if (frame.report, frame.pulse) != (old.report, old.pulse):
            raise ValueError(f"Wait replay disagrees on scan {scan}")
        yield frame


def cases():
    yield from snapshot_support.cases()
    home = grid(contact=(140,))
    drop = grid(62, 67)
    ready = (home,) + (drop,) * 15
    low = proposal(drop, {62: 134})  # 116 after the 18-count margin
    high = proposal(drop, {62: 197})
    hit = proposal(drop, {62: 198, 67: 64, 72: 64, 66: 32})
    for length in (7, 8, 9):
        yield f"wait {length}", ready + (high,) * length + (hit, drop, drop)
    yield "below 116", ready + (low, proposal(drop, {62: 133}), hit)
    yield "shifted switch", ready + (low, proposal(drop, {67: 160}), hit)
    yield "unshifted switch", ready + (low, proposal(drop, {0: 150}), hit)
    yield "active release", ready + (hit, high, hit, drop)
    yield "Home during wait", ready + (low, proposal(high, {140: 300}), hit, drop)
    yield "raw during wait", ready + (low, grid(contact=(0,)), high, hit)

    # A direct crossing needs two 32-count neighbors. A later hit must
    # still use the earlier grid even if an intervening scan lacks support.
    for amount in (31, 32):
        abrupt = proposal(drop, {62: 198, 67: 32, 72: amount})
        yield f"abrupt {amount}", ready + (abrupt, proposal(drop, {62: 199}), hit)
    abrupt = proposal(drop, {62: 198, 67: 32, 72: 32})
    for rise in (63, 64):
        # Release the preceding contact to force replacement before the jump.
        yield f"abrupt peak {rise}", ready + (hit, proposal(drop, {62: 198 - rise}), abrupt)
    background = [c for c in range(140) if c not in (62, 67, 72)]
    yield "abrupt half step", ready + (proposal(abrupt, dict.fromkeys(background[:67], 1)),)
    for amount in (23, 24):
        shifted = grid(62, 67, 72)
        abrupt = proposal(shifted, {62: 198, 67: 32, 72: 32, 66: amount})
        yield f"abrupt witness {amount}", (home,) + (shifted,) * 15 + (abrupt,)
    # A pending corrected rise retains the reference but consumes no
    # Wait scan. A subsequent subthreshold proposal can start a new wait.
    shifted = grid(62, 67, 72, 66)
    pending = proposal(shifted, {62: 198, 67: 64, 72: 64, 66: 32})
    yield "pending then wait", (home,) + (shifted,) * 15 + (
        pending, proposal(shifted, {62: 150}), proposal(pending, {57: 24}), shifted)

    pair = grid(62, 67, 2, 7)
    first = {62: 210, 67: 64, 72: 64, 66: 32}
    second = {2: 198, 7: 64, 12: 64, 6: 32}
    yield "wait pair", (home,) + (pair,) * 15 + (
        proposal(pair, {62: 165}), proposal(pair, first | second), proposal(pair, second), pair, pair)


def compare(device, *, before=margin_probe.predictions, after=predictions, labels=("margin", "Wait")):
    """Compare two probes on the same held and idle recordings."""
    counts = Counter()
    for kind, name, n, frames in reference_age.captures(device):
        rows = [f.samples for f in frames]
        old = list(before(rows))
        new = list(after(rows))
        counts[kind] += 1
        audit = reference_age.audit(frames, new)
        if kind == "idle" and (audit["active"] or audit["clear"]):
            raise ValueError(f"unexpected idle contact on {name}/{n}")
        changed = [i for i, (a, b) in enumerate(zip(old, new, strict=True))
                   if (a.report, a.pulse) != (b.report, b.pulse)]
        if kind == "held" and (window := short_taps.tap_window(name, n)):
            counts["tap windows"] += 1
            left, right = window
            target, = [(i, j) for i, j in short_taps.intervals(frames)
                       if i >= left and (right is None or j <= right)]
            for label, outputs in zip(labels, (old, new), strict=True):
                score = short_taps.score(outputs[left:right], target[0] - left, target[1] - left)
                counts[label + " taps"] += bool(score.hits)
                counts[label + " split"] += score.runs > 1
                counts[label + " late"] += bool(score.late)
            if any(left <= i and (right is None or i < right) for i in changed):
                print(device, name, n, "tap window changed")
                counts["changed tap windows"] += 1
        if changed:
            counts["changed starts"] += 1
            counts["changed scans"] += len(changed)
        if changed or name == "margin-lifts":
            print(device, name, n, len(changed), "changed scans")
            for label, outputs in zip(labels, (old, new), strict=True):
                print(label, reference_window.coverage(frames, outputs))
    return counts


if __name__ == "__main__":
    for device in ("a4", "a4lite"):
        print(device, compare(device))
