"""Experiment 137. Trace single-finger returns after an interrupted held start."""

import argparse
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from statistics import median

from lab import close_holds
from lab.bank_replay import rebase
from lab.baseline import starts_from_log
from lab.coordinates import THRESHOLD
from lab.live_pairs import GENTLE_ROUNDS, RETURN
from lab.local_noise import samples
from lab.retap_neighbor_rise import independent_rise
from lab.retap_rises import checks, evidence
from lab.single_recovery import Single


@dataclass(frozen=True)
class Decision:
    scan: int
    reference: int
    raw: int
    corrected: int
    contacts: int
    anchor: int | None
    replaced: bool
    gate: str
    rises: tuple = ()


def step(model, scan, samples, *, skip_write=False):
    """Explain the first failing check using the pre-scan shifts and reference."""
    raw = samples[:model.width]
    shifts = model.shift
    corrected = max(x + y for x, y in zip(raw, shifts[:model.width], strict=True))
    anchor = model.reference.anchor
    result = model.report(scan, samples)
    if skip_write:
        model.reference.anchor = anchor
    gate, rises = "below", ()
    if result.ordinary:
        gate = "ordinary"
    elif model.paused and corrected >= THRESHOLD:
        if anchor is None:
            raise ValueError("missing rise reference")
        args = dict(enumerate(raw)), dict(enumerate(shifts)), anchor
        peak, near = evidence(*args)
        independent = independent_rise(*args)
        rises = (peak, *near[:3], independent)
        if not checks(peak, near)[1]:
            gate = "cluster"
        elif independent is None or independent < 24:
            gate = "independent"
        else:
            gate = "accepted"
    if result.screen != (gate in ("ordinary", "accepted")):
        raise ValueError("gate disagrees with recovery")
    return gate, corrected, rises


def trace(start, frames):
    """Replay the entire startup. Inspect the reference before each update."""
    model = Single(start.channels, frames[0].scan - 1)
    anchor_scan = None
    for i, frame in enumerate(frames):
        gate, corrected, rises = step(model, frame.scan, frame.samples)
        replaced = not (model.reference.active or model.reference.pending)
        if i >= RETURN:
            yield Decision(frame.scan, frame.peak, max(frame.samples[:start.width]), corrected,
                           sum(bool(word) for word in frame.snapshot[:2]),
                           anchor_scan, replaced, gate, rises)
        if replaced:
            anchor_scan = frame.scan


def transfers():
    """Combine each measured startup with both bank phases of the older log."""
    records = samples("local-touch")[:236]  # Includes 24 samples after the lift.
    for number, (start, frames) in enumerate(close_holds.rounds(), 1):
        for phase in (0, 1):
            rows = [rebase(r[-1], start, r[1] + phase) for r in records]
            yield number, phase, [f.samples for f in frames[:RETURN]] + rows


def earlier():
    """Isolate reference replacement in the sparse hold from experiment 136."""
    for number, phase, rows in transfers():
        trials = []
        for delay in (0, 1, 2):
            model = Single(tuple(range(141)), 16)
            for scan, row in enumerate(rows[:RETURN], 17):
                model.report(scan, row)
            decisions = []
            for i, row in enumerate(rows[RETURN:]):
                # Only the offline comparison knows the real onset. Skip
                # at most two anchor writes, preserving all other state.
                decisions.append(step(model, 17 + RETURN + i, row,
                                      skip_write=93 <= i < 93 + delay))
            trials.append(decisions)
        yield number, phase, trials


def first(rows, field, minimum=THRESHOLD):
    return next((r.scan for r in rows if getattr(r, field) >= minimum), None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?", help="full-rate secondary-gentle recording")
    parser.add_argument("--control", action="store_true", help="use the no-bottom-tap recording")
    args = parser.parse_args()
    if args.control and not args.log:
        parser.error("--control requires a recording")
    if args.log is None:
        print("Startup, phase, first corrected peak, gates, reports delaying 0/1/2 writes")
        for n, phase, trials in earlier():
            counts = [Counter(g for g, _, _ in t[93:212]) for t in trials]
            print(n, phase, trials[0][93][1], dict(counts[0]),
                  [c["ordinary"] + c["accepted"] for c in counts])
        return
    mode = "secondary-control" if args.control else "secondary-gentle"
    runs = list(starts_from_log(args.log, expected=mode))[1::2]
    for n, (pressure, (start, frames)) in enumerate(zip(GENTLE_ROUNDS, runs, strict=True), 1):
        rows = list(trace(start, frames))
        down = [r for r in rows if r.reference >= THRESHOLD]
        print(n, pressure, "median peak", median(r.reference for r in down) if down else None)
        print("First reference, raw, corrected, report", first(rows, "reference"),
              first(rows, "raw"), first(rows, "corrected"), first(rows, "contacts", 1))
        print("Single reports", sum(r.contacts == 1 for r in down), "/", len(down),
              "extra", sum(r.contacts for r in rows if r.reference < THRESHOLD),
              "pairs", sum(r.contacts == 2 for r in rows))
        print("Releases", [f.scan for f in frames[RETURN:] if f.snapshot[-1] and not f.point])
        onset = next((i for i, r in enumerate(rows) if r.corrected >= THRESHOLD), None)
        if onset is not None:
            for row in rows[max(0, onset - 1):onset + 4]:
                print(row)


if __name__ == "__main__":
    main()
