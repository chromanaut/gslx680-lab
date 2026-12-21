"""Experiment 92. Move a one-scan disturbance around three recorded Lite retaps."""

from dataclasses import dataclass

from lab.baseline import starts
from lab.coordinates import GRID, THRESHOLD
from lab.distant_recovery import Distant
from lab.grid_recovery import center_contact
from lab.held import GRID_RETAPS
from lab.peaks import NEIGHBORS, local_peaks


@dataclass(frozen=True)
class Trial:
    number: int
    center: int
    rows: tuple[tuple[int, ...], ...]
    lift: int
    begin: int
    end: int

    def pulse(self, channel, level=THRESHOLD):
        """Replace a single reading on the last held scan. Never move the scoring window."""
        index = self.lift - 1
        row = list(self.rows[index])
        row[channel] = level
        return self.rows[:index] + (tuple(row),) + self.rows[self.lift:]


def trials():
    held = list(starts("grid-lifts-a4lite"))[1::2]
    for n, (retap, (start, frames)) in enumerate(zip(GRID_RETAPS, held, strict=True), 1):
        if not retap:
            continue
        center, down = center_contact(start, frames)
        lift = down.index(False)
        begin = down.index(True, lift)
        end = down.index(False, begin)
        rows = tuple(f.samples for f in frames)
        if not lift or any(down[end:]) or max(rows[lift - 1]) >= THRESHOLD:
            raise ValueError("expected one retap and a quiet raw grid just before lift")
        yield Trial(n, center, rows, lift, begin, end)


@dataclass(frozen=True)
class Outcome:
    decision: int
    shifts: tuple[int, ...]
    retap: tuple[int, ...]
    outside: int
    home: int


def replay(trial, rows):
    rule = Distant(tuple(range(141)), 16)
    tap = []
    outside = home = 0
    region = (trial.center,) + NEIGHBORS[trial.center]
    for index, row in enumerate(rows):
        if index >= trial.lift:
            # Changes take effect only on the scan after the decision.
            home += row[140] + rule.shift[140] >= THRESHOLD
            if trial.begin <= index < trial.end:
                values = [x + y for x, y in zip(row, rule.shift, strict=True)]
                peaks = local_peaks(values)
                tap.append(sum(c in region for c in peaks))
                outside += any(c not in region for c in peaks)
            else:
                outside += any(x + y >= THRESHOLD for x, y in zip(row[:140], rule.shift))
        rule.step(index + 17, row)
    return Outcome(rule.state, tuple(rule.shift), tuple(tap), outside, home)


def sweep(trial, level=THRESHOLD):
    return {c: replay(trial, trial.pulse(c, level)) for c in (*GRID, 140)}


def main():
    for trial in trials():
        base = replay(trial, trial.rows)
        below = sweep(trial, THRESHOLD - 1)
        print("Round", trial.number, "pulse scan", trial.lift + 16)
        print("179 changed outcomes", [c for c, result in below.items() if result != base])
        results = sweep(trial)
        screen = [results[c] for c in GRID]
        changed = [c for c in GRID if results[c].retap != base.retap]
        print("180 baseline retap", base.retap, "changed at", changed)
        print("Screen positions with unchanged shifts", sum(r.shifts == base.shifts for r in screen),
              "delayed corrections", sum(r.decision > base.decision and any(r.shifts) for r in screen),
              "no correction", sum(not any(r.shifts) for r in screen))
        print("Home pulse retap", results[140].retap,
              "outside scans across all cases", sum(r.outside for r in results.values()),
              "Home after lift", sum(r.home for r in results.values()))


if __name__ == "__main__":
    main()
