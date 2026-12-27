"""Experiment 184. Locate contact gaps in swipes on the unmodified reader candidate."""

import argparse
import gzip
from itertools import groupby, islice, pairwise
from pathlib import Path

from lab import candidate_live
from lab.recovery import CLOSED

STYLES = ("normal", "quick", "light")
SERIES = {"swipes": STYLES, "flicks": tuple(f"{style}-flick" for style in STYLES)}
CUES = {108: "down from the top", 456: "up from near the bottom",
        804: "right from the left edge", 1152: "left from the right edge"}


def prompts(style):
    movement = style.replace("-", " ") if style in SERIES["flicks"] else f"{style} swipe"
    return {i: f"{movement.capitalize()} {direction}." for i, direction in CUES.items()}


def blocks(lines):
    lines = iter(lines)
    previous = 0
    first = next(lines, "").strip()
    styles = next((s for s in SERIES.values() if s[0] == first), None)
    if styles is None:
        raise ValueError("expected normal swipes or flicks")
    for index, style in enumerate(styles):
        if index and next(lines, "").strip() != style:
            raise ValueError(f"expected {style}")
        frames, reset, *_ = candidate_live.decode(islice(lines, candidate_live.COUNT + 4), min(CUES) + 1)
        if reset <= previous:
            raise ValueError("swipe starts out of order")
        previous = frames[-1].end
        yield style, frames
    if next(lines, None) is not None:
        raise ValueError("unexpected trailing swipe data")


def trials(frames):
    # A cue follows the report at its index. Require a release before the next cue.
    for cue, end in pairwise((*CUES, len(frames) - 1)):
        window = frames[cue + 1:end + 1]
        if window[-1].active:
            raise ValueError("contact spans cue boundary")
        yield CUES[cue].split()[0], window


def describe(window):
    # Keep short returns and single-scan releases. A missed swipe, a second
    # peak, a Home overlap and a clean lift are different outcomes.
    runs = [(active, list(rows)) for active, rows in groupby(window, key=lambda f: f.active)]
    contacts = [rows for active, rows in runs if active]
    gaps = [len(rows) for active, rows in runs[1:-1] if not active]
    screen = [f for f in window if f.contacts]
    path = "no point"
    if screen:
        first, last = screen[0], screen[-1]
        path = f"{first.scan}-{last.scan} {first.contacts}->{last.contacts}, min peak {min(f.peak for f in screen)}"
    return (f"runs {len(contacts)}, screen scans {len(screen)}, gaps {gaps}, "
            f"{sum(f.home for f in window)} Home, {sum(len(f.contacts) > 1 for f in window)} pairs, "
            f"{sum(f.cancel for f in window)} cancels, {path}")


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    result = []
    with opener(path, "rt", encoding="ascii") as log:
        for style, frames in blocks(log):
            if any(f.recovery not in (0, CLOSED) for f in frames):
                result.append(f"{style} baseline correction during capture")
            for direction, window in trials(frames):
                result.append(f"{style} {direction}: {describe(window)}")
    return "\n".join(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("logs", nargs="+", type=Path)
    for path in parser.parse_args().logs:
        print(replay(path))
