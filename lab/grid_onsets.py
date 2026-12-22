"""Experiment 116. Test the fixed onset rules on independent full-grid holds."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

from lab.baseline import starts_from_log
from lab.below_threshold import RULES, peak, replay
from lab.centered_retaps import peak_channels, reference_values
from lab.combined_recovery import Score, score
from lab.coordinates import THRESHOLD, centroid
from lab.distant_neighbor import replay as neighbor_replay
from lab.grid_recovery import center_contact, verify
from lab.held import BEFORE_SECOND, GRID_TAP_DELAY, ONSET_TRIALS, SECOND_WINDOW
from lab.peaks import local_peaks
from lab.retap_rise_only import proposals_with_home
from lab.retap_rises import evidence
from lab.second_contact import BOTTOM, bottom_issue, near


class Crossing(NamedTuple):
    scan: int
    previous: int
    level: int
    rise: float
    neighbors: tuple[float, ...]


@dataclass(frozen=True)
class Trial:
    center: int
    returned: int | None
    reports: int
    lift: int
    reference: int
    levels: tuple[int, ...]
    crossing: Crossing | None
    scores: tuple[Score, ...]
    issue: str | None


def crossing(start, frames, begin, end):
    """Inspect the first proposed correction inside the reference contact."""
    stream = proposals_with_home(start.channels, frames, pause_home=True)
    for i, (_, extra, _) in enumerate(stream):
        if i >= end:
            break
        if i >= begin and extra is not None:
            raw, shifts, _ = extra
            c = peak(raw, shifts)
            previous = frames[i - 1].samples[:-1]
            rise, neighbors = evidence(raw, shifts, previous)
            return Crossing(frames[i].scan, previous[c] + shifts[c], raw[c] + shifts[c],
                            rise, tuple(neighbors[:3]))
    return None


def reports(start, frames, distant):
    # Compare two earlier rules separately from the experiment 115 variants.
    columns = replay(start, frames)
    guard, partial = zip(*neighbor_replay(start.channels, frames, limits=(24,)), strict=True)
    if columns[1] != guard:
        raise ValueError("inconsistent Guard replay")
    return columns + (distant.screen, partial)


def analyze(start, frames, second, retap, *, model=reports):
    current, distant = verify(start, frames)
    center, down = center_contact(start, frames)
    if not down[0] or all(down):
        raise ValueError("missing initial hold or lift")
    lift = down.index(False)
    reports = [i for i, f in enumerate(frames[:lift]) if f.point is not None]
    issue = None
    if lift < BEFORE_SECOND + SECOND_WINDOW:
        issue = "early lift"
    elif any(f.home or f.bezel >= THRESHOLD for f in frames):
        issue = "Home activity"
    elif second:
        issue = bottom_issue(start, frames, lift, reports)
    elif reports:
        issue = "contact during control hold"

    # A stronger center finger can hide a simultaneous bottom touch.
    bottom = []
    for i, frame in enumerate(frames[:lift]):
        values = reference_values(start, frame)[:140]
        if any(centroid(values, c)[1] >= BOTTOM for c in local_peaks(values)):
            bottom.append(i)
    if bottom != reports:
        issue = issue or "bottom reference disagrees with reports"

    # Use only the untouched calibration to locate the reference retap.
    cue = BEFORE_SECOND + SECOND_WINDOW + GRID_TAP_DELAY
    begin = end = len(frames)
    returned = None
    high = 0
    if retap:
        begin = next((i for i in range(max(lift, cue), end) if down[i]), end)
        end = next((i for i in range(begin, end) if not down[i]), end)
        if begin == end or end + 24 > len(frames):
            issue = issue or "missing or incomplete retap"
        else:
            high = max(f.peak for f in frames[begin:end])
            cells = {c for f in frames[begin:end] if f.peak == high for c in peak_channels(start, f)}
            if len(cells) == 1:
                returned, = cells
            if returned is None or not near(center, returned):
                issue = issue or "uncertain retap location"
    if any(not near(center, c) for f in frames[begin:end]
           for c in local_peaks(reference_values(start, f)[:140])):
        issue = issue or "remote contact during retap"
    if any(f.down for f in frames[lift:begin] + frames[end:]):
        issue = issue or "extra reference contact"

    columns = model(start, frames, distant)
    if columns[0] != current.screen or any(s[:lift] != current.screen[:lift] for s in columns):
        raise ValueError("unexpected change to ordinary or held reports")
    if begin < end:
        scores = tuple(score(s, begin, end, lift) for s in columns)
        onset = crossing(start, frames, begin, end)
    else:
        scores = tuple(Score(0, 0, 0, 0, 0, 0, sum(s[lift:]), 0) for s in columns)
        onset = None
    return Trial(center, returned, len(reports), frames[lift].scan, high,
                 current.peaks[begin:end], onset, scores, issue)


def trials(path, *, model=reports):
    segments = list(starts_from_log(path, expected="grid-onsets"))
    if len(segments) != 2 * len(ONSET_TRIALS):
        raise ValueError("expected one fresh reference per trial")
    return [analyze(start, frames, *plan, model=model)
            for (start, frames), plan in zip(segments[1::2], ONSET_TRIALS, strict=True)]


def matched(a, b):
    """Compare only the assigned pair, before considering any replay outcome."""
    return (not a.issue and not b.issue and near(a.center, b.center)
            and a.returned is not None and b.returned is not None and near(a.returned, b.returned))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    rows = trials(parser.parse_args().log)
    print("Active scans in reference tap, early and late reports", *RULES, "Distance", "Partial")
    for n, row in enumerate(rows, 1):
        print(n, "held", row.center, "returned", row.returned, "reports before lift", row.reports,
              "lift", row.lift, "peak", row.reference, "live levels", row.levels, row.issue or "")
        print("  counts", *((s.scans, s.early, s.late) for s in row.scores))
        if row.crossing:
            print("  first proposal, previous and current level, peak and neighbor rises", *row.crossing)
    for i in range(0, len(rows) - 2, 2):
        print("Pair", 1 + i // 2, "matched" if matched(rows[i], rows[i + 1]) else "excluded")


if __name__ == "__main__":
    main()
