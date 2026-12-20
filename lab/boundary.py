"""Replay timed additions to one live electrode across the end of calibration."""

import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path

from lab import boundary_model, gestures
from lab.boundary_model import OFFSETS, REPEAT, REPORTS
from lab.recovery import CLOSED


@dataclass(frozen=True)
class Trial:
    samples: int
    strength: int
    offset: int  # first affected scan relative to the first report

    @property
    def index(self):
        if not self.strength:
            return 0
        return (1 if self.strength == 400 else 7) + OFFSETS.index(self.offset)

    @property
    def command(self):
        return "\x07" + chr(ord("a") + self.index * 2 + (self.samples == 8))

    @property
    def marker(self):
        signature = "47534c4d" if self.samples == 8 else "47534c4c"
        return f"B {signature} {self.index}"


def schedule(mode):
    if mode == "idle":
        return [Trial(n, 0, 0) for n in (32, 8)]
    if mode != "touch":
        raise ValueError("invalid boundary mode")
    return [Trial(n, strength, offset) for repeat in range(3)
            for strength in (400, 220) for offset in OFFSETS
            for n in ((32, 8) if (offset + repeat) % 2 == 0 else (8, 32))]


def check(trial, frames):
    closed = False
    for i, f in enumerate(frames):
        closed = closed or f.active
        if f.recovery != (CLOSED if closed else 0):
            raise ValueError(f"unexpected recovery at scan {f.scan}")
        if not f.active:
            continue
        if not trial.strength or not (trial.offset <= i < trial.offset + 4 or REPEAT <= i < REPEAT + 4):
            raise ValueError(f"unexpected activity at scan {f.scan}")
        if f.home or f.cancel or f.contacts != {1: (352, 480)}:
            raise ValueError(f"unexpected point at scan {f.scan}")
    # decode_frames already matched every point and release pulse to its slot.
    return boundary_model.responses([f.peak for f in frames])


def verify(lines):
    lines = iter(lines)

    def take():
        return next(lines, "").strip()

    last = 0
    results = {}
    for trial in schedule(take()):
        tag, reset, prepared, uploaded = take().split()
        reset, prepared, uploaded = int(reset), int(prepared), int(uploaded)
        if tag != "T" or not last < reset < prepared < uploaded:
            raise ValueError("invalid reset timestamps")
        rows = [take() for _ in range(REPORTS)]
        frames = gestures.decode_frames(rows, 0, first_scan=2 * trial.samples + 1)
        if frames[0].end <= uploaded or (frames[0].width and int(rows[0].split()[2]) <= uploaded):
            raise ValueError("report before upload")
        last = frames[-1].end
        if take() != trial.marker or take() != "END":
            raise ValueError("invalid input readback or trial end")
        results.setdefault(trial, []).append(check(trial, frames))
    if take() != "DONE" or next(lines, None) is not None:
        raise ValueError("invalid capture end")
    return results


def summary(results):
    def counts(numbers):
        return "/".join(str(numbers.count(n)) for n in range(3))

    lines = []
    for trial, pairs in results.items():
        label = f"{trial.samples:2} samples"
        if not trial.strength:
            lines.append(f"{label}, {REPORTS} clear reports")
            continue
        first, again = zip(*pairs)
        if not lines:
            lines.append("Trials per pulse (zero/single/split)")
        lines.append(f"{label}, +{trial.strength}, onset {trial.offset:+d}, "
                     f"first {counts(first)}, repeat {counts(again)}")
    return "\n".join(lines)


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return summary(verify(log))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(replay(parser.parse_args().path))
