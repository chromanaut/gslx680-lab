"""Experiment 164. Test an older reference without feeding it back into recovery."""

from enum import IntEnum
from itertools import groupby
from typing import NamedTuple

from lab import reference_age, reference_cost, short_taps, slow_approach, snapshot_probe
from lab.distant_probe import grid
from lab.live_pairs import RETURN
from lab.onset_baseline import burst
from lab.retap_deficit import Correction
from lab.rise_probe import proposal


class Decision(IntEnum):
    SKIP = 0
    CURRENT = 1
    REJECT = 2
    OLDER = 3


class Observation(NamedTuple):
    decision: Decision
    anchor: tuple[int, ...] | None
    held: bool


def observations(rows, *, model=None):
    """Observe each eligible crossing without feeding the older grid back."""
    history = reference_cost.Snapshots(3, 0, 6)
    if model is None:
        model = Correction(18)
    for scan, row in enumerate(rows, 17):
        shifts = model.shift
        peak = history.collect(row, shifts) if model.paused and any(shifts[:140]) else None
        report = model.report(scan, row)
        if peak is None:
            decision = Decision.SKIP
        elif report.screen:
            decision = Decision.CURRENT
        elif slow_approach.supported(row, shifts, history.older, peak):
            decision = Decision.OLDER
        else:
            decision = Decision.REJECT
        ref = model.reference
        yield Observation(decision, ref.anchor, ref.active or ref.pending)


def cases():
    yield from snapshot_probe.cases()
    drop = grid(62, 67)
    home = grid(contact=(140,))
    prefix = (home,) + (drop,) * 5
    approach = proposal(drop, {62: 135})
    hit = proposal(drop, {62: 198, 67: 64, 72: 64, 66: 32})
    # One count on the third neighbor distinguishes the two saved grids.
    weak = proposal(drop, {66: 1})
    for length in (10, 13):
        for passes in (True, False):
            quiet = [drop] * length
            quiet[-7 if passes else -10] = weak
            yield f"slot {length} {passes}", prefix + tuple(quiet) + (approach, hit)

    ready = prefix + (drop,) * 10
    yield "age 32", ready + (approach,) * 22 + (hit,)
    yield "age 33", ready + (approach,) * 23 + (hit,)
    yield "current wins", ready + (proposal(drop, {62: 134}), hit, hit)
    yield "Home resets", ready + (approach, home, hit)
    yield "ordinary wins", ready + (approach, grid(contact=(139,)), hit)
    # Four rises plus 66 other positive cells put the median at +0.5.
    background = [c for c in range(140) if c not in (62, 67, 72, 66)]
    yield "half step", ready + (approach, proposal(hit, dict.fromkeys(background[:66], 1)))

    shifted = grid(62, 67, 72, 66)
    for amount in (23, 24):
        peak = proposal(shifted, {62: 198, 67: 64, 72: 64, 66: 32, 57: amount})
        yield f"witness {amount}", (home,) + (shifted,) * 15 + (proposal(shifted, {62: 135}), peak)
    # The first proposal passes the rise checks, but has no unshifted
    # witness. The second needs the original pending reference to pass.
    waiting = proposal(shifted, {62: 198, 67: 64, 72: 64, 66: 32})
    yield "pending", (home,) + (shifted,) * 15 + (proposal(shifted, {62: 134}),
                                                 waiting, proposal(waiting, {57: 24}))
    for neighbor in (144, 220):
        yield f"false hold {neighbor}", tuple(burst([grid()] * 21, 1, neighbor=neighbor))


def spans(trace):
    """Inclusive scan numbers for each uninterrupted decision."""
    for outcome, group in groupby(enumerate(trace, 17), key=lambda item: item[1]):
        scans = [scan for scan, _ in group]
        if outcome:
            yield outcome, scans[0], scans[-1]


def compare(frames, trace):
    """Compare first reports after the return cue on the same recorded rows."""
    rows = [f.samples for f in frames]
    wait = reference_age.replay(rows, 0)
    confirmed = reference_cost.replay(rows, reference_cost.Snapshots(3, 0, 6))

    def first(outputs):
        return next((f.scan for f, out in zip(frames[RETURN:], outputs[RETURN:], strict=True)
                     if out.report[0]), None)

    phases = [phase for phase, *_ in snapshot_probe.states(rows)]
    runs = [(start, end, start + phases[start - frames[0].scan])
            for outcome, start, end in spans(trace) if outcome == Decision.OLDER]
    untouched = next((f.scan for f in frames[RETURN:] if f.down), None)
    return runs, untouched, first(wait), first(confirmed)


def main():
    idle = held = taps = candidates = 0
    for device in ("a4", "a4lite"):
        for kind, name, n, frames in reference_age.captures(device):
            trace = [o.decision for o in observations(f.samples for f in frames)]
            if kind == "idle":
                idle += 1
                if any(trace):
                    raise ValueError(f"unexpected idle decision on {device} {name}/{n}")
                continue
            held += 1
            if window := short_taps.tap_window(name, n):
                taps += 1
                if Decision.OLDER in trace[slice(*window)]:
                    raise ValueError(f"unexpected fallback in tap window on {device} {name}/{n}")
            if Decision.OLDER in trace:
                candidates += trace.count(Decision.OLDER)
                runs, untouched, wait, confirmed = compare(frames, trace)
                print(device, name, n, "start/end/source", runs, "untouched", untouched,
                      "Wait", wait, "confirmed", confirmed)
    print(held, "held starts,", idle, "idle starts,", taps, "tap windows,", candidates, "candidate scans")


if __name__ == "__main__":
    main()
