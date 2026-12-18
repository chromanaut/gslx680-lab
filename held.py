"""Compare reports with sensor readings relative to an untouched startup."""

import argparse
from dataclasses import dataclass
import gzip
from itertools import groupby
from pathlib import Path
import re
import struct

from coordinates import THRESHOLD
from recovery import CLOSED, Recovery
from reports import unpack_point


@dataclass(frozen=True)
class Frame:
    scan: int
    point: tuple[int, int] | str | None
    peak: int   # strongest center channel relative to the untouched reference
    delta: int  # strongest center channel relative to the running baseline
    low: int    # most negative difference in the same rows
    raw: int    # peak before correction

    @property
    def down(self):
        return self.peak >= THRESHOLD


class Start:
    def __init__(self, reply, reference=None, *, recover=False, model=False):
        self.recover = recover
        self.model = model
        self.rule = Recovery(20) if recover or model else None
        tag = "{" if recover else "("
        if not reply.startswith(tag) or not re.fullmatch(r" [0-3]( [0-9a-f]{8}){40}", reply[1:]):
            raise ValueError("invalid startup sums")
        _, index, *words = reply.split()
        self.index = int(index)
        sums = [int(word, 16) for word in words]
        if max(sums) > 32 * 65535:
            raise ValueError("invalid baseline sum")
        means = [(value + 16) >> 5 for value in sums]
        self.means = (means[:20], means[20:])
        self.offsets = [[a - b for a, b in zip(current, clean)]
                        for current, clean in zip(self.means, reference or self.means)]
        self.scan = self.heartbeat = 64

    def frame(self, reply):
        size = 12 if self.recover else 11
        if not re.fullmatch(rf"\) \d+ \d+( [0-9a-f]{{8}}){{{size}}}", reply):
            raise ValueError("invalid held frame")
        _, scan, live, point, *words = reply.split()
        scan, live = int(scan), int(live)
        if scan != self.scan + 1 or not scan <= live < scan + 7 or live < self.heartbeat:
            raise ValueError("missed or stale scan")
        self.scan, self.heartbeat = scan, live
        # B8 is the index before two warm-up changes. Odd indices select A.
        bank = 0 if (self.index + scan) & 1 else 1
        status = int(words.pop(0), 16) if self.recover else None
        delta = struct.unpack("<20h", struct.pack("<10I", *(int(w, 16) for w in words)))
        peak = max(d + offset for d, offset in zip(delta, self.offsets[bank]))
        report = unpack_point(int(point, 16))
        if max(delta) >= THRESHOLD and report is None:
            raise ValueError("missing report above running threshold")
        effective = self.rule.step(scan, delta, status) if self.rule else max(delta)
        if self.recover and ((status & 0xffff) >= THRESHOLD) != (report is not None):
            raise ValueError("controller peak and report disagree")
        if self.model:
            # Project detection only. The unrecorded rows preclude a full centroid.
            report = "screen" if effective >= THRESHOLD else None
        return Frame(scan, report, peak, effective, min(delta), max(delta))


def wait_for(start, read, down, count):
    frames = []
    streak = 0
    for _ in range(3200):
        f = start.frame(read(")"))
        frames.append(f)
        streak = streak + 1 if f.down == down else 0
        if streak == count:
            return frames
    raise ValueError(f"timed out waiting for {'contact' if down else 'release'}")


def check_tap(start, read, cue, trial):
    held = [start.frame(read(")")) for _ in range(24)]
    a, b = map(max, start.offsets)
    if min(a, b) < THRESHOLD or not all(f.down for f in held):
        raise ValueError("hold did not span startup")
    cue("Lift")
    released = wait_for(start, read, False, 24)
    cue("Tap the same spot once")
    waiting = wait_for(start, read, True, 1)
    tap = waiting[-1:] + wait_for(start, read, False, 24)
    before = sum(f.point is not None for f in held + released + waiting[:-1])
    contacts = [list(g) for active, g in groupby(tap, lambda f: f.point is not None) if active]
    peak = max(f.peak for f in tap)
    delta = max(f.delta for f in tap if f.down)
    detail = ""
    if start.rule:
        raw = max(f.raw for f in tap if f.down)
        state = start.rule.state
        when = "none" if state in (0, CLOSED) else f"scan {state}"
        detail = f", uncorrected peak {raw}, lift at {released[-24].scan}, correction {when}"
    cue(f"{trial}/10 hold offsets {a}/{b}, lift minimum {min(f.low for f in released[-24:])}, "
        f"{before} early reports, tap peaks {peak}/{delta}, "
        f"{len(contacts)} reported contacts{detail}")
    return (not before and len(contacts) == 1
            and all(f.point != "bezel" and f.down for f in contacts[0]))


def experiment(mode, read, cue, *, model=False):
    recover = mode.startswith("recover-")
    if recover and model:
        raise ValueError("use the model with an original held-start recording")
    mode = mode.removeprefix("recover-")
    op = "{" if recover else "("
    if mode not in ("idle", "touch"):
        raise ValueError("unknown held-start mode")
    start = Start(read(op), recover=recover, model=model)
    reference = start.means
    for _ in range(32):
        if start.frame(read(")")).point is not None:
            raise ValueError("reference startup was not clear")
    results = []
    for trial in range(1, 11):
        if mode == "touch":
            cue(f"{trial}/10 Hold the center")
            wait_for(start, read, True, 16)
        start = Start(read(op), reference, recover=recover, model=model)
        if mode == "touch":
            results.append(check_tap(start, read, cue, trial))
        else:
            frames = [start.frame(read(")")) for _ in range(96)]
            peak = max(f.peak for f in frames)
            reports = sum(f.point is not None for f in frames)
            results.append(peak < THRESHOLD and not reports and (not start.rule or not start.rule.state))
            cue(f"{trial}/10 idle peak {peak}, {reports} reports")
    label = "recovery " if recover else ""
    if model:
        label = "model "
    return f"{label}{mode}  {sum(results)}/10 clean trials"


def replay(path, cue=print, *, model=False):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        mode = log.readline().strip()
        result = experiment(mode, lambda op: log.readline().strip(), cue, model=model)
        if log.readline().strip() != "end" or log.read(1):
            raise ValueError("missing end or extra data")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--model", action="store_true", help="project lift recovery on the original two rows")
    args = parser.parse_args()
    print(replay(args.path, model=args.model))
