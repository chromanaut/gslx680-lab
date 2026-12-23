"""Experiment 138. Replay uninterrupted sample sequences from gentle center taps."""

from copy import deepcopy
from dataclasses import dataclass

from lab.bank_replay import rebase
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD
from lab.gentle_center import step
from lab.held import BEFORE_SECOND, GRID_TAP_DELAY, ONSET_TRIALS, SECOND_WINDOW
from lab.peaks import local_peaks
from lab.single_recovery import Single


CUE = BEFORE_SECOND + SECOND_WINDOW + GRID_TAP_DELAY


@dataclass(frozen=True)
class Trial:
    unit: str
    startup: int
    gesture: int
    rows: list
    contact: range


def transfers():
    """Keep each reader's own bank alignment, startup and full-rate taps."""
    for unit in ("a4", "a4lite"):
        runs = list(starts("grid-onsets-" + unit))[1::2]
        for n, ((bottom, _), (dst, frames)) in enumerate(zip(ONSET_TRIALS, runs, strict=True), 1):
            if not bottom:
                continue
            prefix = [f.samples for f in frames[:CUE]]
            for j, (src, source) in enumerate(runs, 1):
                if (src.index - dst.index) % 2 or len(source) != 1025:
                    raise ValueError("incompatible scan banks or length")
                rows = prefix.copy()
                down = []
                for i, frame in enumerate(source[CUE:], CUE):
                    ref = reference_values(src, frame)
                    if frame.down:
                        if len(local_peaks(ref)) != 1:
                            raise ValueError("expected a single reference contact")
                        down.append(i)
                    rows.append(rebase(ref, dst, src.index + frame.scan))
                if n == j and rows != [f.samples for f in frames]:
                    raise ValueError("identity transfer changed the recording")
                contact = range(down[0], down[-1] + 1) if down else range(0)
                if list(contact) != down or bool(down) != ONSET_TRIALS[j - 1][1]:
                    raise ValueError("unexpected reference interval")
                yield Trial(unit, n, j, rows, contact)


def replay(trial):
    """Branch at known onset, then rejoin when the reference agrees again."""
    model = Single(tuple(range(141)), 16)
    models = [model]
    decisions = ([], [], [])
    for i, row in enumerate(trial.rows):
        if i < CUE:
            model.report(i + 17, row)
            continue
        if not model.paused:
            raise ValueError("startup was never interrupted")
        if row[140] + model.shift[140] >= THRESHOLD:
            raise ValueError("unexpected Home")
        if i in trial.contact:
            if i == trial.contact.start:
                models.extend([deepcopy(model), deepcopy(model)])
            for delay, variant in enumerate(models):
                skip = i - trial.contact.start < delay
                decisions[delay].append(step(variant, i + 17, row, skip_write=skip))
        else:
            for variant in models:
                if variant.report(i + 17, row).screen:
                    raise ValueError("report outside the reference tap")
            # Reference writes cannot affect the correction history. Once
            # all references match, the rest of the replay is identical.
            if len(models) > 1 and all(v.reference == model.reference for v in models[1:]):
                models = [model]
    return decisions


def hits(decisions):
    return sum(gate in ("ordinary", "accepted") for gate, _, _ in decisions)


def compare():
    for trial in transfers():
        original, one, two = replay(trial)
        for changed in (one, two):
            if [d[1] for d in original] != [d[1] for d in changed]:
                raise ValueError("reference update affected peak correction")
        yield trial, original, (hits(original), hits(one), hits(two))


def main():
    print("Reader, startup, tap, reference length, first decision, detections skipping 0/1/2 writes")
    cases = list(compare())
    for trial, decisions, counts in cases:
        print(trial.unit, trial.startup, trial.gesture, len(decisions),
              decisions[0][:2] if decisions else "clear", counts)
    for unit in ("a4", "a4lite"):
        taps = [c for t, _, c in cases if t.unit == unit and t.contact]
        columns = list(zip(*taps, strict=True))
        print(unit, "detected taps", [sum(map(bool, c)) for c in columns],
              "of", len(taps), "active scans", [sum(c) for c in columns])


if __name__ == "__main__":
    main()
