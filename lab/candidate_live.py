"""Replay live reports from the uninstrumented Experiment 181 reader candidate."""

import argparse
import gzip
import hashlib
from itertools import groupby, pairwise
from pathlib import Path
from statistics import median

from lab import gestures
from lab.recovery import CLOSED
from tools.reader_candidate import BASELINE, PACKED_SHA256, PROGRAM, SIGNATURE

COUNT = 1512
CUES = {
    108: "Hold center with your left hand.",
    360: "Keep holding. Add a finger on the right.",
    610: "Lift only the right finger.",
    810: "Lift everything.",
    1020: "Hold the Home spot on the bezel.",
    1300: "Lift.",
}


def check_build(build):
    """Refuse a stale bridge before opening the reader."""
    packed = (build / f"{PROGRAM}.bin").read_bytes()
    if hashlib.sha256(packed).hexdigest() != PACKED_SHA256 or (build / "gsl_probe.bin").read_bytes().count(packed) != 1:
        raise ValueError("rebuild the bridge with the Experiment 181 candidate")


def heartbeat(line, expected):
    tag, when, signature, scan = line.split()
    if tag != "H" or signature != f"{SIGNATURE:08x}" or int(scan) != expected:
        raise ValueError(f"invalid candidate heartbeat at scan {expected}")
    return int(when)


def check_touch(frames):
    # The center finger must retain its ID while the second joins and leaves.
    states = [(tuple(sorted(f.contacts)), f.home) for f in frames]
    runs = [(key, len(list(group))) for key, group in groupby(states)]
    clear = ((), False)
    center = ((1,), False)
    if [key for key, _ in runs] != [clear, center, ((1, 2), False), center, clear, ((), True), clear]:
        raise ValueError(f"unexpected contact sequence {runs}")
    index = 0
    for (_, length), cue, limit in zip(runs[:-1], CUES, [*list(CUES)[1:], COUNT], strict=True):
        index += length
        if not cue < index < limit:
            raise ValueError(f"contact changed outside cue interval at scan {frames[index].scan}")
    for f in frames:
        if 1 in f.contacts:
            x, y = f.contacts[1]
            if abs(x - 320) > 160 or abs(y - 448) > 224 or (2 in f.contacts and f.contacts[2][0] <= x):
                raise ValueError(f"unexpected finger placement at scan {f.scan}")


def decode(lines, quiet):
    timing, first, *rows, final, end = [line.strip() for line in lines]
    if len(rows) != COUNT or end != "END":
        raise ValueError("invalid or incomplete candidate capture")
    tag, reset, prepared, uploaded = timing.split()
    reset, prepared, uploaded = int(reset), int(prepared), int(uploaded)
    ready = heartbeat(first, BASELINE + 1)
    # The bridge waits for one more report to read the final completed slot.
    finished = heartbeat(final, BASELINE + COUNT + 1)
    frames = gestures.decode_frames(rows, quiet, first_scan=BASELINE + 1)
    if tag != "T" or not 0 < reset < prepared < uploaded < ready < frames[0].end < frames[-1].end < finished:
        raise ValueError("invalid candidate timing")
    return frames, reset, prepared, uploaded, ready


def verify(lines):
    lines = iter(lines)
    mode = next(lines, "").strip()
    if mode not in ("idle", "touch"):
        raise ValueError("invalid candidate mode")
    frames, reset, prepared, uploaded, ready = decode(lines, COUNT if mode == "idle" else min(CUES) + 1)
    for f in frames:
        if f.cancel or f.recovery != (CLOSED if f.scan >= BASELINE + 1025 else 0):
            raise ValueError(f"unexpected cancel or recovery at scan {f.scan}")
    if mode == "touch":
        check_touch(frames)
    intervals = [b.end - a.end for a, b in pairwise(frames)]
    widths = [f.width for f in frames if f.width]
    result = (f"{mode}, upload {(uploaded - prepared)/1000:.2f} ms, "
              f"reset to first heartbeat {(ready - reset)/1000:.2f} ms, "
              f"median report interval {median(intervals)/1000:.2f} ms")
    if widths:
        result += f", GPIO9 {min(widths)}–{max(widths)} us"
    return result + "\n" + gestures.summary(frames)


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return verify(log)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    for path in parser.parse_args().logs:
        print(replay(path))
