"""Experiment 185. Record downward strokes with the full-grid retry probe."""

import argparse
from dataclasses import dataclass
from itertools import pairwise
from pathlib import Path

from lab import held, live_pairs
from lab.baseline import starts_from_log
from lab.coordinates import THRESHOLD
from lab.paths import EXAMPLES
from lab.peaks import NEIGHBORS

# Give four cues in each 1,025-scan window, with time for a clear start.
CUES = (80, 320, 560, 800)
PATHS = (("center", "left", "center", "right"),
         ("right", "center", "left", "center"),
         ("center", "right", "center", "left"))

DIRECTIONS = (("top", "down"), ("left", "right"), ("bottom", "up"), ("right", "left"))
HOLDOUT = tuple(tuple(f"{edge.capitalize()}. {action.format(direction)}." for edge, direction in DIRECTIONS)
                for action in ("Swipe {} to center", "Short flick {}", "Swipe {} to center, then tap there"))

PACED_CUES = (60, 540)
PACED = tuple(tuple(f"{edge.capitalize()}. {action.format(direction)}." for edge, direction in pair)
              for action in ("Swipe {}", "Flick {}", "Swipe {}, then tap")
              for pair in (DIRECTIONS[:2], DIRECTIONS[2:]))

GLIDE = "Glide. Swipe right, finish lightly."
RETAP = "Retap. Swipe right, lift and tap lightly."

WEAK_PATHS = (("Middle", "Right"), ("Left", "Middle"), ("Right", "Middle"), ("Middle", "Left"))
WEAK = tuple(tuple(f"{lane}. Down and tap." for lane in pair) for pair in WEAK_PATHS)

TAP_CUES = (60, 220, 380, 540, 700, 860)
TAPS = (("Gentle tap.",) * 6, ("Normal tap.",) * 6) * 2

SCHEDULES = {
    "retry-taps": (TAPS, TAP_CUES),
    "retry-swipes": (PATHS, CUES),
    "retry-holdout": (HOLDOUT, CUES),
    "retry-paced": (PACED, PACED_CUES),
    "retry-weak": (WEAK, PACED_CUES),
    "retry-delivery": (((GLIDE, RETAP), (RETAP, GLIDE)) * 2, PACED_CUES),
    "retry-right": ((("Left. Flick right.",) * 2,) * 2, PACED_CUES),
}


def trials(read, cue, mode="retry-swipes"):
    blocks, times = SCHEDULES[mode]
    for paths in blocks:
        means = live_pairs.reference(read, cue, 0, tag="j")
        start = held.Start(read("j"), means, tag="j")
        prompts = dict(zip(times, paths, strict=True))
        frames = []
        for i in range(start.rule.last_scan + 1 - start.scan):
            if i in prompts:
                cue(prompts[i] if mode != "retry-swipes" else f"Top {prompts[i]}. Swipe down.")
            frames.append(held.read_frame(start, read))
        live_pairs.verify(frames, tag="j")
    if mode == "retry-swipes":
        return "Recorded 12 downward swipe windows"
    return f"Recorded {sum(map(len, blocks))} holdout windows"


def strokes(path):
    # Replay checks the reference and every published point, ID and pulse.
    starts = list(starts_from_log(path, expected="retry-swipes"))
    for paths, (start, frames) in zip(PATHS, starts[1::2], strict=True):
        if any(start.rule.shift) or any(f.screen_peak != max(0, max(f.samples[:140])) for f in frames):
            raise ValueError("expected uncorrected screen peaks")
        for f in frames:
            first, second, header, _ = f.snapshot
            if f.home or second or header & 0x100 or bool(first) != (f.screen_peak >= THRESHOLD):
                raise ValueError(f"expected a single screen finger or clear at scan {f.scan}")
        if any(f.point for f in frames[:CUES[0]]):
            raise ValueError("contact before first cue")
        for label, (a, b) in zip(paths, pairwise((*CUES, len(frames))), strict=True):
            window = frames[a:b]
            if not any(f.point for f in window) or window[-1].point:
                raise ValueError("missing stroke or missing release before next cue")
            yield label, window


def neighbor(frame):
    screen = frame.samples[:140]
    leader = screen.index(max(screen))
    return max(screen[i] for i in NEIGHBORS[leader])


def project(frames, onset, keep):
    """Only the peak gate changes. No delay, interpolation or new tracking rules."""
    active = False
    hits = []
    for frame in frames:
        active = frame.screen_peak >= (keep if active else onset)
        if active:
            hits.append(frame.scan)
    return hits


def gaps(hits):
    return [range(a + 1, b) for a, b in pairwise(hits) if b > a + 1]


@dataclass
class Score:
    split: int = 0
    gaps: int = 0
    missing: int = 0
    later: int = 0
    longest: int = 0
    restarts: int = 0


def score(windows, onset, keep):
    result = Score()
    for _, frames in windows:
        last = max(f.scan for f in frames if f.point)
        hits = project(frames, onset, keep)
        breaks = gaps(hits)
        result.split += bool(breaks)
        result.gaps += len(breaks)
        result.missing += sum(map(len, breaks))
        result.later += hits[-1] > last
        result.longest = max(result.longest, hits[-1] - last)
        result.restarts += sum(g.stop > last for g in breaks)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?", default=EXAMPLES / "swipe-grid-a4.log.gz")
    windows = list(strokes(parser.parse_args().log))
    for n, (label, frames) in enumerate(windows, 1):
        hits = [f.scan for f in frames if f.point]
        print(f"{n} {label}: {len(hits)} reports, scans {hits[0]}–{hits[-1]}")
        for gap in gaps(hits):
            print("  clear", gap.start, "through", gap.stop - 1)
            for scan in gap:
                f = frames[scan - frames[0].scan]
                print("   ", scan, "peak", f.screen_peak, "strongest neighbor", neighbor(f))
    for keep in (THRESHOLD, 160, 140, 120, 100):
        for onset in dict.fromkeys((THRESHOLD, keep)):
            print(f"{onset}/{keep}", score(windows, onset, keep))


if __name__ == "__main__":
    main()
