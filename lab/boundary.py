"""Replay timed additions to one live electrode across the end of calibration."""

import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path

from lab import boundary_model, gestures
from lab.boundary_model import OFFSETS, OVERLAPS, REPEAT, REPORTS
from lab.recovery import CLOSED


MODES = ("idle", "touch", "paired-idle", "paired-touch", "overlap-idle", "overlap-touch")


@dataclass(frozen=True)
class Trial:
    samples: int
    strength: int
    offset: int  # first affected scan relative to the first report
    method: str = "mean"
    sustained: bool = False

    @property
    def end(self):
        return 4 if self.sustained else self.offset + 4

    @property
    def again(self):
        return 220 if self.sustained and self.strength else self.strength

    @property
    def index(self):
        if self.strength not in (0, 220, 400):
            raise ValueError("pulse strength unsupported by the bridge")
        if not self.strength:
            return 0
        if self.sustained:
            return (13 if self.strength == 400 else 21) + OVERLAPS.index(-self.offset)
        return (1 if self.strength == 400 else 7) + OFFSETS.index(self.offset)

    @property
    def command(self):
        if self.sustained and self.samples == 8 and self.method in ("paired", "second"):
            if not self.index:
                return "\x07A" if self.method == "paired" else "\x07N"
            return "\x07" + chr(0x21 + (self.index - 13) * 2 + (self.method == "second"))
        if self.sustained or (self.samples, self.method) not in ((8, "mean"), (32, "mean"), (8, "paired")):
            raise ValueError("unsupported calibration mode")
        if self.method == "paired":
            return "\x07" + chr(ord("A") + self.index)
        return "\x07" + chr(ord("a") + self.index * 2 + (self.samples == 8))

    @property
    def marker(self):
        signature = "47534c4d" if self.samples == 8 else "47534c4c"
        if self.method == "paired":
            signature = "47534c4e"
        elif self.method == "second":
            signature = "47534c4f"
        return f"B {signature} {self.index}"


def schedule(mode):
    if mode not in MODES:
        raise ValueError("invalid boundary mode")
    sustained = mode.startswith("overlap-")
    if sustained:
        variants = ((8, "paired"), (8, "second"))
        offsets = [-n for n in OVERLAPS]
    else:
        control = (8, "paired") if mode.startswith("paired-") else (32, "mean")
        variants = (control, (8, "mean"))
        offsets = OFFSETS
    if mode.endswith("idle"):
        return [Trial(n, 0, 0, method, sustained) for n, method in variants]
    return [Trial(n, strength, offset, method, sustained) for repeat in range(3)
            for strength in (400, 220) for i, offset in enumerate(offsets)
            for n, method in (variants if (i + repeat) % 2 == 0 else reversed(variants))]


def check(trial, frames):
    closed = False
    for i, f in enumerate(frames):
        closed = closed or f.active
        if f.recovery != (CLOSED if closed else 0):
            raise ValueError(f"unexpected recovery at scan {f.scan}")
        if not f.active:
            continue
        if not trial.strength or not (trial.offset <= i < trial.end or REPEAT <= i < REPEAT + 4):
            raise ValueError(f"unexpected activity at scan {f.scan}")
        if f.home or f.cancel or f.contacts != {1: (352, 480)}:
            raise ValueError(f"unexpected point at scan {f.scan}")
    # decode_frames already matched every point and release pulse to its slot.
    values = [f.peak for f in frames]
    if trial.sustained and trial.strength:
        return boundary_model.classify(values[:4]), boundary_model.classify(values[REPEAT:REPEAT + 4])
    return boundary_model.responses(values)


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
    def counts(numbers, categories):
        return "/".join(str(numbers.count(n)) for n in categories)

    lines = []
    for trial, pairs in results.items():
        label = f"{trial.samples:2} samples"
        if trial.method != "mean":
            label = f"{trial.method} {trial.samples} samples"
        if not trial.strength:
            lines.append(f"{label}, {REPORTS} clear reports")
            continue
        first, again = zip(*pairs)
        categories = boundary_model.OUTCOMES if trial.sustained else ("zero", "single", "split")
        if not lines:
            lines.append(f"Trials per pulse ({'/'.join(categories)})")
        keys = categories if trial.sustained else range(3)
        lines.append(f"{label}, +{trial.strength}, onset {trial.offset:+d}, "
                     f"first {counts(first, keys)}, repeat {counts(again, keys)}")
    return "\n".join(lines)


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return summary(verify(log))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(replay(parser.parse_args().path))
