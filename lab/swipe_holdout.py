"""Experiment 187. Score fresh swipe and swipe-then-tap windows without tuning Motion."""

import argparse
from dataclasses import dataclass
from itertools import groupby, pairwise
from pathlib import Path

from lab import swipe_grid
from lab.baseline import starts_from_log
from lab.confirmed_retry import Confirmed
from lab.coordinates import GRID, PITCH
from lab.distant_probe import grid
from lab.margin_probe import predictions
from lab.paths import EXAMPLES
from lab.secondary_probe import snapshot
from lab.swipe_continuation import distance, project


@dataclass(frozen=True)
class Run:
    first: int
    last: int
    start: tuple[int, int]
    end: tuple[int, int]
    jumps: int


def runs(outputs):
    """Report every screen run, including singletons. Keep cue intent out of segmentation."""
    for active, frames in groupby(enumerate(outputs), lambda x: bool(x[1].report[0])):
        if active:
            points = [(i, out.report[0][0][1]) for i, out in frames]
            jumps = sum(distance(a, b) > PITCH for (_, a), (_, b) in pairwise(points))
            yield Run(points[0][0], points[-1][0], points[0][1], points[-1][1], jumps)


def compare(before, after):
    """Count clear scans remaining in each original gap and extension beyond the last run."""
    original = list(runs(before))
    projected = list(runs(after))
    gaps = []
    for a, b in pairwise(original):
        remaining = sum(not o.report[0] for o in after[a.last + 1:b.first])
        gaps.append((b.first - a.last - 1, remaining))
    later = projected[-1].last - original[-1].last if original else 0
    return original, projected, gaps, later


def windows(path, mode="retry-paced"):
    labels, times = swipe_grid.SCHEDULES[mode]
    starts = list(starts_from_log(path, expected=mode))
    for prompts, (_, frames) in zip(labels, starts[1::2], strict=True):
        # Run the model from calibration, without resetting state between cues.
        rows = [f.samples for f in frames]
        original = list(predictions(rows, model=Confirmed()))
        for f, out in zip(frames, original, strict=True):
            if snapshot(f.scan, out) != f.snapshot:
                raise ValueError(f"report mismatch at scan {f.scan}")
        motion = list(project(rows, original, "Motion"))
        if any(o.pulse for o in original[:times[0]]):
            raise ValueError("activity before the first cue")
        # Pilot gestures crossed cue boundaries. Preserve whole blocks.
        cuts = times
        if mode == "retry-holdout":
            prompts = (" / ".join(prompts),)
            cuts = (0,)
        elif mode == "retry-taps":
            # Six identical cues per block. Some taps straddle cue boundaries.
            cue, = set(prompts)
            prompts, cuts = (cue,), (0,)
        for cue, (a, b) in zip(prompts, pairwise((*cuts, len(frames))), strict=True):
            if original[b - 1].pulse or motion[b - 1].pulse:
                raise ValueError(f"missing quiet tail after {cue}")
            before = original[a:b]
            # A Home overlap, pair or cancellation invalidates a single-finger comparison.
            if any(home or cancel or len(points) > 1 for points, home, cancel in (o.report for o in before)):
                raise ValueError(f"unexpected Home, pair or cancel during {cue}")
            yield cue, before, motion[a:b], frames[a:b]


def gap_signals(original, frames):
    """Read the strongest channel and its strongest neighbor in each original break."""
    for left, right in pairwise(original):
        yield [(f.scan, f.screen_peak, swipe_grid.neighbor(f))
               for f in frames[left.last + 1:right.first]]


def tap_inputs():
    """Keep real stroke tails, then replace the rest with one synthetic, unambiguous tap."""
    path = EXAMPLES / "swipe-grid-a4.log.gz"
    for n, (_, frames) in enumerate(swipe_grid.strokes(path), 1):
        rows = [f.samples for f in frames]
        last = max(i for i, f in enumerate(frames) if f.point)
        # Aim at the nearest electrode to the last projected position, even
        # when the previous scan was already clear and its peak is noise.
        motion = list(project(rows, predictions(rows, model=Confirmed()), "Motion"))
        for gap in range(1, 8):
            start = last + 1 + gap
            x, y = next(o.report[0][0][1] for o in reversed(motion[:start]) if o.report[0])
            near = GRID[10 * (y // PITCH) + x // PITCH]
            for label, cell in (("near", near), ("corner", GRID[0])):
                # This is a replacement, not a sum of two different calibrations.
                trial = rows[:start] + [grid(contact=(cell,))] * 4 + [grid()] * 2
                yield n, gap, label, trial, start, (x, y)


def tap_cases():
    for n, gap, label, trial, start, previous in tap_inputs():
        last = start - gap - 1
        before = list(predictions(trial, model=Confirmed()))
        after = list(project(trial, before, "Motion"))
        old, new, gaps, _ = compare(before, after)
        if old[-1].first != start or old[-2].last != last or old[-1].last != start + 3:
            raise ValueError("expected an isolated tap after the original stroke")
        merged = gaps[-1][1] == 0
        if merged != (new[-1].first < start):
            raise ValueError("inconsistent tap boundary")
        jump = merged and distance(previous, after[start].report[0][0][1]) > PITCH
        yield n, gap, label, merged, jump


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--pilot", dest="mode", action="store_const", const="retry-holdout",
                       help="score the first recording by block")
    modes.add_argument("--right", dest="mode", action="store_const", const="retry-right",
                       help="score four rightward flicks")
    args = parser.parse_args()
    if args.log is None:
        if args.mode:
            parser.error("recording mode requires a log")
        cases = list(tap_cases())
        for gap in range(1, 8):
            for label in ("near", "corner"):
                group = [(n, jump) for n, g, loc, merged, jump in cases if g == gap and loc == label and merged]
                print("gap", gap, label, "merged strokes", [n for n, _ in group],
                      "jumps", sum(jump for _, jump in group))
        return
    for cue, before, after, frames in windows(args.log, args.mode or "retry-paced"):
        old, new, gaps, later = compare(before, after)
        print(cue, "runs", len(old), "->", len(new), "gaps", gaps, "later", later)
        for gap in gap_signals(old, frames):
            print("  gap", gap[0][0], "to", gap[-1][0], "minimum peak", min(p for _, p, _ in gap))
            if len(gap) <= 10:
                print("  (scan, peak, neighbor)", gap)
        for name, group in (("original", old), ("Motion", new)):
            print(" ", name, *group)


if __name__ == "__main__":
    main()
