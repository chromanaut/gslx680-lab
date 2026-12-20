"""Check repeated resets, lift recovery and extended idle on the combined program."""

import argparse
import gzip
from itertools import groupby
from math import ceil
from pathlib import Path
from statistics import median

from lab import gestures
from lab.held import lift_groups
from lab.recovery import CLOSED


SHORT, FULL = 96, 1025
HELD = {"home": 864, "center": 1512}
COMMANDS = {HELD["center"]: 0x11, FULL: 0x12, SHORT: 0x13, HELD["home"]: 0x14}
SHORT_COMMANDS = {HELD["center"]: 0x01, FULL: 0x02, SHORT: 0x03}
SECOND_COMMANDS = {HELD["center"]: 0x0e, FULL: 0x0f, SHORT: 0x10}
SECOND_SIGNATURE = "47534c50"
WATCH = 0x15
IDLE = [SHORT] * 30 + [FULL]


def trial_counts(mode, short):
    if mode == "idle":
        return IDLE
    # Use the longer recording for both short-baseline holds to allow
    # for spoken cues and a complete release before capture stops.
    return [HELD["center"] if short else HELD[mode]]


def prompts(mode, *, short=False):
    if mode == "center":
        return {
            108: "Lift.",
            330: "Hold the center again with your left hand.",
            600: "Keep holding center. Touch the right side of the screen with a second finger.",
            970: "Lift only the center finger. Keep holding the right side.",
            1260: "Lift everything.",
        }
    return {
        108: "Lift.",
        330: "Hold Home again.",
        600: "Keep holding Home. Add a finger at screen center.",
        970: "Lift only Home.",
        1260: "Lift everything.",
    } if short else {
        108: "Lift.",
        270: "Hold Home again.",
        415: "Add a finger at screen center.",
        570: "Lift only Home.",
        720: "Lift everything.",
    }


def held_result(mode, frames, changes, *, short=False):
    if not changes.startswith("+ "):
        raise ValueError("missing lift trace")
    initial, late, overflow = lift_groups(changes[2:], separate=True)
    channels = sorted(initial | late)
    home = mode == "home"
    if overflow or (home and channels != [140]) or (not home and 140 in channels):
        raise ValueError("wrong recovery region or overflow")
    commit = frames[-1].recovery
    lift, press, add, remove, clear = prompts(mode, short=short)
    if not frames[lift].scan < commit < frames[press].scan:
        raise ValueError("missing or mistimed lift correction")
    for f in frames:
        if f.recovery != (commit if f.scan >= commit else 0) or f.cancel:
            raise ValueError(f"unexpected recovery or cancellation at scan {f.scan}")
        if 1 in f.contacts:
            x, y = f.contacts[1]
            if abs(x - 320) > 160 or abs(y - 448) > 224:
                raise ValueError("first finger outside the center")
        if 2 in f.contacts and f.contacts[2][0] <= f.contacts.get(1, (320, 0))[0]:
            raise ValueError("second finger did not stay on the right")
    # A continuous overlap, then only the second contact, then one release.
    states = [(tuple(sorted(f.contacts)), f.home) for f in frames]
    empty = ((), False)
    middle = [((), True), ((1,), True), ((1,), False)] if home else [
        ((1,), False), ((1, 2), False), ((2,), False)]
    runs = [(key, len(list(rows))) for key, rows in groupby(states)]
    if [key for key, _ in runs] != [empty, *middle, empty]:
        raise ValueError(f"unexpected sequence {runs}")
    offset = 0
    for (_, length), cue, limit in zip(runs[:-1], (press, add, remove, clear),
                                       (add, remove, clear, len(frames)), strict=True):
        offset += length
        if not cue < offset < limit:
            raise ValueError("contact changed outside its cue interval")
    return f"correction at scan {commit}, channels {channels}, overlap {runs[2][1]} scans"


def verify(lines):
    lines = iter(lines)

    def take():
        line = next(lines, None)
        if line is None:
            raise ValueError("incomplete startup capture")
        return line.strip()

    mode, duration = take().split()
    second = mode.startswith("second-")
    short = second or mode.startswith("short-")
    mode = mode.removeprefix("second-" if second else "short-")
    first_scan = 17 if short else 65
    closed = first_scan + 1024
    expected_signature = "47534c4a" if short else "47534c47"
    if second:
        expected_signature = SECOND_SIGNATURE
    seconds = int(duration)
    idle = mode == "idle"
    if mode not in ("idle", "home", "center") or (seconds < 6 if idle else seconds != 0):
        raise ValueError("invalid startup mode or duration")

    ready, uploads = [], []
    last = peak = 0
    for count in trial_counts(mode, short):
        tag, reset, prepared, uploaded = take().split()
        reset, prepared, uploaded = int(reset), int(prepared), int(uploaded)
        if tag != "T" or not last < reset < prepared < uploaded:
            raise ValueError("invalid reset times")
        quiet = count if idle else list(prompts(mode, short=short))[1]
        frames = gestures.decode_frames([take() for _ in range(count)], quiet, first_scan=first_scan)
        if frames[0].end <= uploaded:
            raise ValueError("report before upload")
        last = frames[-1].end
        ready.append(frames[0].end - reset)
        uploads.append(uploaded - prepared)
        if idle:
            for f in frames:
                if f.recovery != (CLOSED if f.scan == closed else 0):
                    raise ValueError(f"unexpected idle recovery at scan {f.scan}")
                peak = max(peak, f.peak)
        else:
            outcome = held_result(mode, frames, take(), short=short)
        if take() != (f"END {SECOND_SIGNATURE}" if second else "END"):
            raise ValueError("missing trial end")

    # Bound both the sampling interval and the observed scan rate. A final
    # advancing counter alone cannot rule out an interruption mid-run.
    start, scan = last, frames[-1].scan
    while last - start < seconds * 1_000_000:
        tag, time, signature, current = take().split()
        time, current = int(time), int(current)
        elapsed = (time - last) / 1e6
        if (tag != "H" or signature != expected_signature or not 1.99 <= elapsed <= 2.5
                or not 50 <= (current - scan) / elapsed <= 59):
            raise ValueError("invalid idle heartbeat or cadence")
        last, scan = time, current
    if take() != "DONE" or next(lines, None) is not None:
        raise ValueError("invalid capture end")
    if not idle:
        return f"{mode}: {outcome}"
    times = sorted(ready[:-1])
    p95 = times[ceil(.95 * len(times)) - 1]
    return (f"{len(times)} starts, reset to ready median/p95 {median(times)/1000:.2f}/{p95/1000:.2f} ms, "
            f"median upload {median(uploads[:-1])/1000:.2f} ms\n"
            f"Full window closed at {closed}, highest screen peak across starts {peak}, "
            f"{(last-start)/1e6:.2f} s idle through scan {scan}")


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return verify(log)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(replay(parser.parse_args().path))
