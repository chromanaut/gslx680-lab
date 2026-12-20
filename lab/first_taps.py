"""Compare the first screen contact and three edge taps after an untouched reset."""

import argparse
import gzip
from itertools import groupby
from pathlib import Path

from lab import gestures, starts
from lab.recovery import CLOSED


SAMPLES_PER_BANK = {"idle": (32, 8), "touch": (32, 8, 8, 32), "second-touch": (8, 8)}
CUES = {24: "Gentle center", 270: "Left", 516: "Right", 762: "Bottom"}


def on_target(target, x, y):
    if target == "Gentle center":
        return abs(x - 320) <= 160 and abs(y - 448) <= 224
    if target == "Bottom":
        return abs(x - 320) <= 160 and y >= 736
    return abs(y - 448) <= 224 and (x <= 160 if target == "Left" else x >= 480)


def score(frames):
    # Cues follow the indexed frame. Require a clear sample at both boundaries.
    boundaries = [*CUES, len(frames) - 1]
    for (i, target), end in zip(CUES.items(), boundaries[1:], strict=True):
        window = frames[i:end + 1]
        runs = [list(group) for active, group in groupby(window, lambda f: f.active) if active]
        if len(runs) != 1 or window[0].active or window[-1].active:
            yield False, f"{target}: {len(runs)} contacts or incomplete release"
            continue
        tap = runs[0]
        if any(f.home or f.cancel or set(f.contacts) != {1} for f in tap):
            yield False, f"{target}: unexpected Home, cancellation or finger IDs"
            continue
        x, y = tap[0].contacts[1]
        ok = all(on_target(target, *f.contacts[1]) for f in tap)
        yield ok, (f"{target}: scans {tap[0].scan}-{tap[-1].scan}, first ({x}, {y}), "
                   f"peak {max(f.peak for f in tap)}, {'clean' if ok else 'off target'}")


def verify(lines):
    lines = iter(lines)

    def take():
        return next(lines, "").strip()

    mode = take()
    if mode not in SAMPLES_PER_BANK:
        raise ValueError("invalid first-tap mode")
    idle = mode == "idle"
    second = mode == "second-touch"
    expected_end = f"END {starts.SECOND_SIGNATURE}" if second else "END"
    last = 0
    result = []
    for n in SAMPLES_PER_BANK[mode]:
        tag, reset, prepared, uploaded = take().split()
        reset, prepared, uploaded = int(reset), int(prepared), int(uploaded)
        if tag != "T" or not last < reset < prepared < uploaded:
            raise ValueError("invalid reset timestamps")
        quiet = starts.FULL if idle else min(CUES) + 1
        frames = gestures.decode_frames([take() for _ in range(starts.FULL)], quiet, first_scan=2 * n + 1)
        if frames[0].end <= uploaded or take() != expected_end:
            raise ValueError("invalid upload or trial end")
        last = frames[-1].end
        # A contact closes the lift search. With no contact the window expires
        # on the last recorded scan, 1,024 scans after the first report.
        first = next((f for f in frames if f.active), None)
        deadline = first.scan if first else frames[-1].scan
        for f in frames:
            if f.recovery != (CLOSED if f.scan >= deadline else 0):
                raise ValueError(f"unexpected lift recovery at scan {f.scan}")
        ready = (frames[0].end - reset) / 1000
        label = "second-lowest of 8" if second else str(n)
        result.append(f"{label} samples per bank, ready {ready:.2f} ms")
        if idle:
            result.append(f"{len(frames)} clear scans, peak {max(f.peak for f in frames)}")
        else:
            if first:
                result.append(f"First contact {(first.end - frames[0].end) / 1e6:.2f} s after ready")
            taps = list(score(frames))
            result.extend(detail for _, detail in taps)
            result.append(f"{sum(ok for ok, _ in taps)}/{len(taps)} clean taps")
    if take() != "DONE" or next(lines, None) is not None:
        raise ValueError("invalid capture end")
    return "\n".join(result)


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return verify(log)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(replay(parser.parse_args().path))
