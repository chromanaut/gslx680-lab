"""Experiment 90. Replay a held start and bottom contact on all 141 channels."""

import argparse
from dataclasses import dataclass
from pathlib import Path

from lab.baseline import starts_from_log
from lab.centered_retaps import Sample, reference_values
from lab.coordinates import THRESHOLD
from lab.distant_recovery import compare, edge_runs
from lab.held import BEFORE_SECOND, GRID_RETAPS, GRID_TAP_DELAY, SECOND_WINDOW, band_start
from lab.peaks import NEIGHBORS, local_peaks
from lab.recovery import CLOSED
from lab.retap_coverage import Band, target
from lab.second_contact import BOTTOM, bottom_issue


@dataclass(frozen=True)
class Trial:
    center: int
    bottom: int
    other_hold_scans: int
    issue: str | None
    lift: int
    decision: int
    shifts: tuple[int, ...]
    tap: int
    extra_reference: int
    detected: tuple[int, int]
    outside: tuple[int, int]
    home: tuple[int, int]
    band_matches: bool | None


def verify(start, frames):
    """Replay ordinary recovery independently of the recorded status and trace."""
    if start.channels != tuple(range(141)):
        raise ValueError("need the complete grid and Home")
    current, _, candidate = compare(start.channels, frames)
    observed = candidate if start.distant else current
    if (observed.peaks != tuple(f.screen_peak for f in frames)
            or observed.home != tuple(f.home for f in frames)
            or observed.state != start.rule.state or observed.shifts != tuple(start.rule.shift)):
        raise ValueError("replay disagrees with controller")
    return current, candidate


def center_contact(start, frames):
    """Locate the center finger independently of bottom contact or correction."""
    center = target(start)
    if center is None or not 30 <= center < 110 or min(bank[center] for bank in start.offsets) < THRESHOLD:
        raise ValueError("uncertain held center")
    region = (center,) + NEIGHBORS[center]
    down = []
    for f in frames:
        values = reference_values(start, f)
        down.append(max(values[c] for c in region) >= THRESHOLD)
    return center, down


def matches_band(candidate, placement, frames, bottom):
    """Hide the other ten rows and reproduce experiment 89's remote contact proxy."""
    first = band_start([f.point[1] for f in placement[-16:]])
    if first < 30:
        return None
    channels = tuple(range(first, first + 40)) + (140,)
    peaks = {frames[i].scan: frames[i].screen_peak for i in bottom}
    band = [Sample(f.scan, tuple(f.samples[c] for c in channels)) for f in frames]
    _, _, reduced = edge_runs(Band(channels, 40), band, peaks)
    return (candidate.state == reduced.state and candidate.screen == reduced.screen
            and candidate.home == reduced.home
            and {c: v for c, v in enumerate(candidate.shifts) if v}
            == {c: v for c, v in zip(channels, reduced.shifts[1:], strict=True) if v})


def score(run, frames, center, lift, begin, end):
    """A remote peak during the retap is an outside report, even if simultaneous."""
    if begin < end and run.state not in (0, CLOSED) and frames[begin].scan <= run.state + 1:
        raise ValueError("retap before the final correction is known")
    region = (center,) + NEIGHBORS[center]
    screen = run.screen
    outside = sum(screen[lift:begin]) + sum(screen[end:])
    active = 0
    for f in frames[begin:end]:
        levels = [v + s for v, s in zip(f.samples[:-1], run.shifts[:-1], strict=True)]
        peaks = local_peaks(levels)
        # The recorder gives the strongest point. Check all peaks for stray touches.
        if peaks and peaks[0] in region:
            active += 1
        outside += any(c not in region for c in peaks)
    return active, outside, sum(run.home)


def analyze(start, frames, retap, placement):
    current, candidate = verify(start, frames)
    center, down = center_contact(start, frames)
    if all(down):
        raise ValueError("no center lift")
    lift = down.index(False)
    reports = [i for i, f in enumerate(frames[:lift]) if isinstance(f.point, tuple)]
    bottom = [i for i in reports if frames[i].point[1] >= BOTTOM]
    issue = bottom_issue(start, frames, lift, reports, require_closure=not start.distant)
    if lift < BEFORE_SECOND + SECOND_WINDOW:
        issue = "early lift"
    if any(f.home or f.bezel >= THRESHOLD for f in frames[:lift]):
        issue = "Home during hold"

    # Score only the first center contact following an explicit retap cue.
    # A second contact or anything on a no-retap trial stays in the outside count.
    cue = BEFORE_SECOND + SECOND_WINDOW + GRID_TAP_DELAY
    begin = end = len(frames)
    if retap:
        begin = next((i for i in range(max(cue, lift), end) if down[i]), end)
        end = next((i for i in range(begin, end) if not down[i]), end)
        if begin == end or end + 24 > len(frames):
            issue = issue or "missing or incomplete retap"

    changed = tuple(i for i, shift in enumerate(candidate.shifts) if shift)
    extra = sum(down[lift:]) - (end - begin)
    active, outside, home = zip(*(score(run, frames, center, lift, begin, end)
                                  for run in (current, candidate)), strict=True)
    if current.peaks[:lift] != candidate.peaks[:lift] or current.home[:lift] != candidate.home[:lift]:
        issue = issue or "changed hold"
    return Trial(center, len(bottom), len(reports) - len(bottom), issue, frames[lift].scan,
                 candidate.state, changed,
                 end - begin, extra, active, outside, home,
                 matches_band(candidate, placement, frames, bottom))


def trials(path, *, distant=False):
    segments = list(starts_from_log(path, expected="distant-lifts" if distant else "grid-lifts"))
    if len(segments) != 2 * len(GRID_RETAPS):
        raise ValueError("expected one untouched reference per held start")
    return [analyze(start, frames, retap, placement)
            for (_, placement), (start, frames), retap in zip(segments[::2], segments[1::2], GRID_RETAPS, strict=True)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--distant", action="store_true", help="verify a distant-lifts controller recording")
    args = parser.parse_args()
    print("Pairs show ordinary and distant recovery. Decision", CLOSED, "means closed.")
    print("Controller used", "distant" if args.distant else "ordinary", "recovery")
    for n, row in enumerate(trials(args.log, distant=args.distant), 1):
        print(n, row)


if __name__ == "__main__":
    main()
