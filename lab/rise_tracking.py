"""Experiment 126. Follow recovered reports through both contact slots and release."""

from dataclasses import dataclass
from itertools import groupby
from typing import NamedTuple

from lab.coordinates import THRESHOLD
from lab.distant_probe import grid
from lab.distant_recovery import Distant
from lab.guard_paths import full_grids
from lab.peaks import NEIGHBORS, screen
from lab.rise_probe import proposal
from lab.single_recovery import Single
from lab.tracking import assign


class Prediction(NamedTuple):
    report: tuple[list[tuple[int, tuple[int, int]]], bool, bool]
    status: int
    pulse: bool
    shifts: tuple[int, ...]
    extra: bool


def predictions(rows, program="rise", *, recovered_points=None, mixed_point=None,
                track_pair=False, mixed_reference=None, continuation=None, model=None):
    """Expected reports and post-scan shifts, starting after 16 calibration scans."""
    single = program in ("single_replay", "rise_replay", "rise")
    if model is None:
        model = (Single if single else Distant)(tuple(range(141)), 16)
    active = False
    previous = {}
    previous_row = None
    for scan, row in enumerate(rows, 17):
        # The current report uses the shifts from the preceding scan.
        applied = model.shift
        values = [x + y for x, y in zip(row, applied, strict=True)]
        extra = False
        if single:
            result = model.report(scan, row)
            # Experiment 133 keeps an optional second reference exclusively
            # for mixed pairs. Never feed it into single-contact recovery.
            anchor = model.reference.anchor
            if mixed_reference is not None:
                anchor = mixed_reference(row, applied, result, anchor)
            extra = program != "single_replay" and result.screen and not result.ordinary
            if model.paused and not extra:
                values = row
        else:
            model.step(scan, row)
        if extra and recovered_points is not None:
            # Accepted returns keep their last clear reference. Filter only
            # these peaks, before both the count check and ID assignment.
            points = recovered_points(row, applied, model.reference.anchor, values)
        else:
            _, points = screen(values)
        ids = assign(previous, points)
        if (mixed_point is not None and single and model.paused and result.ordinary
                and len(points) == 1 and ids and any(applied)):
            # Preserve the raw position. Compare reserving its solo ID
            # with tracking both points together when a finger joins.
            other = mixed_point(row, applied, anchor, previous)
            if other is None and continuation is not None and len(previous) == 2:
                other = continuation(row, applied, anchor, previous, previous_row, points[0], ids[0])
            if other is not None:
                pair = [points[0], other]
                labels = [ids[0], 3 - ids[0]]
                matched = assign(previous, pair) if previous else labels
                if matched is not None and (track_pair or matched == labels):
                    points, ids = pair, matched
        previous = {} if ids is None else dict(zip(ids, points, strict=True))
        home = values[140] >= THRESHOLD
        report = sorted(previous.items()), home, ids is None
        if single:
            visible = result.ordinary or extra
            if (bool(points), home) != (visible, result.home) or (points and points[0] != result.position):
                raise ValueError(f"scan {scan}: inconsistent recovery and peak reports")
        status = model.state << 16 | max(0, max(values[:140]))
        # An ambiguous assignment cancels tracking but still drives the IRQ.
        down = bool(points or home)
        yield Prediction(report, status, active or down, tuple(model.shift), extra)
        active = down
        previous_row = row


def recordings():
    for exp, n, start, frames in full_grids():
        if start.channels != tuple(range(141)) or [f.scan for f in frames] != list(range(17, 1042)):
            raise ValueError(f"{exp}/{n}: expected a complete full-grid recording")
        yield f"{exp}/{n}", tuple(f.samples for f in frames)


def remote_cells(rows, frames):
    """Which shifted cells outside the winning neighborhood could make a second peak?"""
    for i, frame in enumerate(frames):
        if not frame.extra:
            continue
        shifts = frames[i - 1].shifts
        levels = [rows[i][c] + shifts[c] for c in range(140)]
        winner = levels.index(max(levels))
        for c, shift in enumerate(shifts[:140]):
            if shift and c != winner and c not in NEIGHBORS[winner]:
                # Upper bound while raw screen activity remains below threshold.
                ceiling = THRESHOLD - 1 + shift
                neighbor = max(levels[j] for j in NEIGHBORS[c])
                yield i + 17, c, ceiling, neighbor


def controls():
    """Isolate unsupported secondary peaks while the center passes the rise check."""
    drop = grid(0, 62, 67, 139)
    center = {62: 284, 67: 64, 72: 64, 66: 32}
    prefix = (grid(contact=(140,)),) + (drop,) * 5
    for name, changes in (
        ("center", center),
        ("isolated corner", {0: 244}),
        ("center and corner", center | {0: 244}),
        ("center and both corners", center | {0: 244, 139: 244}),
    ):
        yield name, prefix + (proposal(drop, changes),) + (drop,) * (1024 - len(prefix))


@dataclass
class Audit:
    runs: int = 0
    scans: int = 0
    ordinary: int = 0
    extra: int = 0
    doubles: int = 0
    cancels: int = 0
    home: int = 0
    releases: int = 0
    recovered: int = 0
    extended: int = 0
    joined: int = 0

    def add(self, frames):
        self.runs += 1
        for active, group in groupby(frames, key=lambda f: bool(f.report[0] or f.report[2])):
            contact = list(group)
            added = sum(f.extra for f in contact)
            if active and added:
                if added == len(contact):
                    self.recovered += 1
                elif sum(not extra for extra, _ in groupby(contact, key=lambda f: f.extra)) == 1:
                    self.extended += 1
                else:
                    self.joined += 1
            for f in contact:
                points, home, cancel = f.report
                self.scans += 1
                self.ordinary += active and not f.extra
                self.extra += f.extra
                self.doubles += len(points) == 2
                self.cancels += cancel
                self.home += home
                self.releases += f.pulse and not (active or home)


if __name__ == "__main__":
    audit = Audit()
    for name, rows in recordings():
        frames = list(predictions(rows))
        added = [i for i, f in enumerate(frames, 17) if f.extra]
        if added:
            print(name, "restored scans", *added)
        for scan, c, ceiling, neighbor in remote_cells(rows, frames):
            print(name, scan, "channel", c, "ceiling", ceiling, "highest neighbor", neighbor)
        audit.add(frames)
    print(audit)
    for name, rows in controls():
        print(name, "scan 23", list(predictions(rows))[6].report)
