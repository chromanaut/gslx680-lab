"""Check live finger IDs, Home, cancellations and release pulses against the diagnostic slots."""

import argparse
from dataclasses import dataclass
import gzip
from itertools import groupby, pairwise
import json
from pathlib import Path

from lab.combined import decode_row
from lab.coordinates import THRESHOLD
from lab.paths import TEMPLATES
from lab.reports import unpack_point
from lab.tracking import assign


COUNTS = {"idle": 810, "touch": 4860}


@dataclass
class Frame:
    scan: int
    end: int
    width: int
    contacts: dict[int, tuple[int, int]]
    home: bool
    cancel: bool
    strongest: int | None
    recovery: int
    peak: int

    @property
    def active(self):
        return bool(self.contacts or self.home or self.cancel)


def decode_frames(lines, quiet, *, first_scan=65):
    frames = []
    previous = {}
    for scan, line in enumerate(lines, first_scan):
        last = frames[-1] if frames else None
        row = decode_row(line, scan, last.end if last else 0, last and last.active)
        end, width, report, original, status, peaks, _, first, second = row
        count = peaks >> 16
        # Slots encode a channel as 255 minus its index (0 through 139).
        keys = (peaks >> 8 & 255, peaks & 255)
        n = min(count, 2)
        if (count > 140 or any(k < 116 for k in keys[:n]) or any(keys[n:])
                or len(set(keys[:n])) != n or bool(count) != ((status & 65535) >= THRESHOLD)):
            raise ValueError(f"invalid screen peaks at scan {scan}")
        points = [unpack_point(w) for w in (first, second) if w]
        if len(points) != n or "bezel" in points or (second and not first) or first != (original & 0x7fffffff):
            raise ValueError(f"invalid centroid slots at scan {scan}")
        ids = assign(previous, points) if count <= 2 else None
        previous = {} if ids is None else dict(zip(ids, points, strict=True))
        home = bool(original >> 31)
        if report != (sorted(previous.items()), home, ids is None):
            raise ValueError(f"live report mismatch at scan {scan}")
        if scan < first_scan + quiet and original:
            raise ValueError(f"unexpected activity at scan {scan}")
        frames.append(Frame(scan, end, width, previous, home, ids is None, ids[0] if ids else None,
                            status >> 16, status & 65535))
    return frames


def verify(mode, lines):
    if mode not in COUNTS:
        raise ValueError("unknown gesture mode")
    frames = decode_frames(lines, COUNTS[mode] if mode == "idle" else 162)
    if len(frames) != COUNTS[mode]:
        raise ValueError("incomplete gesture capture")
    return frames


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return verify(log.readline().strip(), log)


def summary(frames):
    result = [f"{len(frames)} scans, {sum(bool(f.width) for f in frames)} pulses, "
              f"{sum(f.cancel for f in frames)} cancellations"]
    for active, group in groupby(frames, lambda f: f.active):
        if not active:
            continue
        run = list(group)
        pairs = sum(len(f.contacts) == 2 for f in run)
        switches = sum(len(a.contacts) == len(b.contacts) == 2 and a.strongest != b.strongest
                       for a, b in pairwise(run))
        home = sum(f.home for f in run)
        overlap = sum(f.home and bool(f.contacts) for f in run)
        start = (run[0].end - frames[0].end) / 1e6
        result.append(f"{start:5.1f}s  {run[0].scan}-{run[-1].scan}  {pairs} pairs, "
                      f"{switches} strength changes, {home} Home, {overlap} overlap")
    return "\n".join(result)


def render(frames, out):
    # Keep measured timing, including the idle periods between gestures.
    data = [[round((f.end - frames[0].end) / 1000), f.scan, f.contacts.get(1), f.contacts.get(2),
             f.strongest, f.home, f.cancel, f.width] for f in frames]
    template = (TEMPLATES / "gestures.html").read_text()
    with out.open("x", encoding="utf-8") as html:
        html.write(template.replace("/*data*/", json.dumps(data, separators=(",", ":"))))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--html", type=Path, help="write a new offline gesture replay")
    args = parser.parse_args()
    trace = load(args.path)
    print(summary(trace))
    if args.html:
        render(trace, args.html)
