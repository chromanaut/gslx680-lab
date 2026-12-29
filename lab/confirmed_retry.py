"""Experiment 166. Confirm older-grid recovery before publishing a contact."""

from lab import approach_wait, margin_probe, reference_cost, secondary_probe, slow_approach
from lab.distant_probe import grid
from lab.rise_probe import proposal
from lab.snapshot_support import Decision, Observation


class Confirmed(approach_wait.Wait):
    """Model the probe's separate attempt counter and installed reference."""

    leader_limit = 24

    def __init__(self):
        super().__init__()
        self.snapshots = reference_cost.Snapshots(3, 0, 6)
        self.uses = 0

    @property
    def trace_word(self):
        """Experiment 167. High half of the live verification slot's Home word."""
        return 0x100 | self.uses << 4 | self.decision

    def report(self, scan, samples):
        self.decision = Decision.SKIP
        shifts = self.shift
        peak = self.snapshots.collect(samples, shifts) if self.paused and any(shifts[:140]) else None
        older = self.snapshots.older
        if older is None:
            self.uses = 0
        elif peak is not None and self.uses < 2:
            if slow_approach.supported(samples, shifts, self.reference.anchor, peak,
                                       leader_limit=self.leader_limit):
                self.decision = Decision.CURRENT
                self.uses = 2
            elif slow_approach.supported(samples, shifts, older, peak, leader_limit=self.leader_limit):
                self.decision = Decision.OLDER
                self.reference.anchor = older
                self.uses += 1
            else:
                self.decision = Decision.REJECT
        result = super().report(scan, samples)
        if self.decision == Decision.OLDER:
            if not result.screen or result.ordinary:
                raise ValueError(f"invalid provisional contact on scan {scan}")
            return result._replace(screen=False, position=None)
        return result


def observations(rows, *, model):
    for scan, row in enumerate(rows, 17):
        model.report(scan, row)
        ref = model.reference
        yield Observation(model.decision, ref.anchor, ref.active or ref.pending)


def predictions(rows):
    """Cross-check against Experiment 161, which consumes the source directly."""
    original = reference_cost.replay(rows, reference_cost.Snapshots(3, 0, 6))
    candidate = margin_probe.predictions(rows, model=Confirmed())
    for scan, (frame, old) in enumerate(zip(candidate, original, strict=True), 17):
        if (frame.report, frame.pulse) != (old.report, old.pulse):
            raise ValueError(f"confirmed replay disagrees on scan {scan}")
        yield frame


def timing_banks():
    """Spend nine scans approaching to force Wait to replace the clear grid."""
    home = grid(contact=(140,))
    drop = grid(62, 67)
    near = proposal(drop, {62: 197})
    hit = proposal(drop, {62: 198, 67: 64, 72: 64, 66: 32})
    for label, tail in (
        ("confirm", (hit, hit, drop)),
        ("retry", (hit, near, hit, hit, drop)),
        ("spent", (hit, near, hit, near, hit, hit, drop)),
        ("Home", (hit, home, hit, hit, drop)),
        ("ordinary", (hit, grid(contact=(139,)), hit, hit, drop)),
    ):
        yield label, (home, drop, near) + tail + (drop,) * (11 - len(tail))

    pair = grid(62, 67, 2, 7)
    first = {62: 210, 67: 64, 72: 64, 66: 32}
    second = {2: 198, 7: 64, 12: 64, 6: 32}
    both = proposal(pair, first | second)
    yield "pair", (home, pair, proposal(pair, {62: 197}), both, both, proposal(pair, second)) + (pair,) * 8

    limits = dict(secondary_probe.additional())["distinct limits"]
    full, peaks = limits[1], limits[6]
    yield "distinct limits", (home, full, proposal(full, {10: 197}), peaks, peaks) + (full,) * 9


def expand(bank):
    home, drop, near = bank[:3]
    return (home,) + (drop,) * 15 + (near,) * 9 + bank[3:]


def timing_cases():
    for name, bank in timing_banks():
        yield name, expand(bank)


def cases():
    yield from approach_wait.cases()
    yield from timing_cases()
    rows = dict(timing_cases())["confirm"]
    drop, near, hit = rows[1], rows[16], rows[25]
    for age in (32, 33):
        yield f"retry age {age}", rows[:26] + (near,) * (age - 20) + (hit, hit, drop)
    yield "new quiet run", rows[:26] + (drop,) * 15 + rows[16:]


def trials(read, cue):
    from lab.held import Start, read_frame
    from lab.secondary_probe import snapshot
    from lab.snapshot_timing import summary

    provisional, other = [], []
    for index, (name, rows) in enumerate(timing_cases()):
        expected = list(predictions(rows))
        start = Start(read("\x0a" + chr(ord(")") + index)), tag="k")
        waits = []
        for row, prediction in zip(rows, expected, strict=True):
            frame = read_frame(start, read)
            if frame.samples != row or frame.snapshot != snapshot(frame.scan, prediction):
                raise ValueError(f"{name} input, tracking or pulse mismatch on scan {frame.scan}")
            waits.append(frame.polls)
            group = provisional if start.rule.decision == Decision.OLDER else other
            group.append(frame.polls)
        cue(f"{name}  minimum {min(waits)} polls on scan {17 + waits.index(min(waits))}")
    cue(summary("provisional", provisional))
    cue(summary("other", other))
    return "All retry inputs, reports and pulses matched"


if __name__ == "__main__":
    for device in ("a4", "a4lite"):
        print(device, approach_wait.compare(device, before=approach_wait.predictions,
                                            after=predictions, labels=("Wait", "Confirmed")))
