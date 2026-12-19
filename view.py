"""Generate an offline, interactive view of a GSL probe log."""

import gzip
import json
from itertools import groupby
from math import dist
from pathlib import Path
from statistics import median
import struct
import sys

from coordinates import GRID, PITCH, THRESHOLD, position, reference
from peaks import quiet_offsets, screen, screen_median
from reports import decode, decode_peaks
from tracking import track


def read(line):
    t, tag, address, before, after, irq, data, *report = line.split()
    if tag not in ("I", "F") or address not in ("5f80", "60c0") or len(report) > 1 or (tag == "I" and report):
        raise ValueError("unrecognized buffer record")
    samples = struct.unpack("<160H", bytes.fromhex(data))
    contact = None
    if report:
        header, y, x = struct.unpack("<IHH", bytes.fromhex(report[0]))
        # Keep the first point for replay, but only compare single-contact reports.
        count = header & 255
        contact = [x & 4095, y & 4095, y >> 12, count] if count else []
    return (float(t), address, (int(after, 16) - int(before, 16)) & 0xffffffff,
            int(irq), contact, tag, samples)


def baseline(rows):
    base = {}
    for addr in ("5f80", "60c0"):
        idle = [r[-1] for r in rows if r[0] < 5 and r[1] == addr]
        if len(idle) < 3:
            raise ValueError("missing idle readings for " + addr)
        base[addr] = list(map(median, zip(*idle)))
    return base


def analyze(rows):
    if len({r[-2] for r in rows}) > 1:
        raise ValueError("cannot mix scan sources")
    controller = bool(rows) and rows[0][-2] == "C"
    base = None if controller else baseline(rows)
    frames, peaks = [], []
    last = -1
    for t, addr, dt, irq, contact, tag, samples in rows:
        delta = samples if controller else [round(x - y) for x, y in zip(samples, base[addr])]
        peak = max(delta[:150])
        if (controller or t >= 5) and peak >= THRESHOLD:
            if t - last > .35:
                peaks.append(len(frames))
            elif peak > frames[peaks[-1]][5]:
                peaks[-1] = len(frames)
            last = t
        frames.append((t, addr, dt, irq, contact, peak, tag, delta))
    return frames, peaks


def load(log):
    opener = gzip.open if log.suffix == ".gz" else open
    with opener(log, "rt", encoding="ascii") as f:
        rows = []
        last = 0
        for line in f:
            time, reply = line.strip().split(maxsplit=1)
            if reply.startswith(("> ", '" ')):
                # Controller records supply a scan number and signed differences.
                # The peak probe also supplies channels and the completed wait.
                details = None
                if reply.startswith('"'):
                    last, point, delta, channels, polls = decode_peaks(reply, last)
                    details = dict(channels=channels, polls=polls)
                else:
                    last, point, delta = decode(reply, last)
                rows.append((float(time), last, details, None, point, "C", delta))
            else:
                rows.append(read(line))
        return rows


def locate(frames):
    """Keep a sample aligned with each heatmap, excluding the initial baseline."""
    if frames and frames[0][6] == "C":
        return [(frame[4], None) for frame in frames]
    return [(position(delta), reference(contact)) if t >= 5 else (None, None)
            for t, _, _, _, contact, _, _, delta in frames]


def pair_runs(frames, estimates):
    """Summarize uninterrupted runs of two peaks in the sampled controller reports."""
    runs = []
    for pair, indices in groupby(range(len(estimates)), lambda i: len(estimates[i][1]) == 2):
        if not pair:
            continue
        rows = list(indices)
        closest = min(rows, key=lambda i: dist(*estimates[i][1]))
        separation = dist(*estimates[closest][1]) / PITCH
        joined = sum(estimates[i][0] == 1 for i in rows)
        print(f"{frames[rows[0]][0]:.2f}–{frames[rows[-1]][0]:.2f} s  {len(rows)} pairs, "
              f"{joined} in one region, closest {separation:.2f} cells at {frames[closest][0]:.2f} s")
        runs.append(closest)
    return runs


def render(log, out):
    rows = load(log)
    frames, peaks = analyze(rows)
    points = locate(frames)
    payload = dict(data=frames, peaks=peaks, points=points, grid=GRID, pitch=PITCH)
    if frames and frames[0][6] == "C":
        payload["offsets"] = [round(screen_median(f[-1])) for f in frames]
        payload["localOffsets"] = [quiet_offsets(f[-1]) for f in frames]
        estimates = [screen(f[-1]) for f in frames]
        if any(f[2] is not None for f in frames):
            if any(f[2] is None for f in frames):
                raise ValueError("cannot mix coordinate and peak probes")
            waits = {}
            for frame, (_, centers) in zip(frames, estimates):
                waits.setdefault(len(centers), []).append(frame[2]["polls"])
            for count, polls in sorted(waits.items()):
                print(f"{count} screen peaks  {len(polls)} samples  {min(polls)}–{max(polls)} wait polls  "
                      f"median {median(polls):g}")
        if any(len(centers) > 1 for _, centers in estimates):
            ids = list(track(centers for _, centers in estimates))
            payload.update(estimates=estimates, pairs=pair_runs(frames, estimates), ids=ids)
    html = Path(__file__).with_name("view.html").read_text()
    with out.open("x") as f:
        f.write(html.replace("/*data*/", json.dumps(payload, separators=(",", ":"))))
    print(f"{len(rows)} reads, {len(peaks)} signal peaks, {out}")
    errors = [dist(point, ref) for point, ref in points if isinstance(point, tuple) and ref is not None]
    if errors:
        print(f"{len(errors)} paired screen positions, median separation {median(errors):.1f} sensor units")


if __name__ == "__main__":
    render(Path(sys.argv[1]), Path(sys.argv[2]))
