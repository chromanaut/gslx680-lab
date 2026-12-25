"""Experiment 145. Test the shape of a second contact after a held startup."""

import argparse
from functools import partial
from itertools import combinations
from typing import NamedTuple

from lab import confirm_pairs, false_pairs, slow_lifts
from lab.coordinates import GRID, NOISE
from lab.retap_timing import rises


RULES = ("Close", "Grow", "Three", "Wide", "Falloff")
POSITION = {c: divmod(i, 10) for i, c in enumerate(GRID)}


class Shape(NamedTuple):
    candidate: confirm_pairs.Evidence
    support: set[tuple[int, int]]
    falling: set[tuple[int, int]]


def wide(vectors):
    """Two neighbors more than 90 degrees apart about the proposed peak."""
    return any(x * u + y * v < 0 for (x, y), (u, v) in combinations(vectors, 2))


def measure(raw, shifts, anchor):
    candidate = confirm_pairs.evidence(raw, shifts, anchor)
    if candidate is None:
        return None
    delta = rises(range(140), raw[:140], anchor)
    return Shape(candidate, *directions(candidate.peak, candidate.support, shifts, delta))


def directions(peak, neighbors, shifts, delta):
    """Check eligible neighbors independently of the center's absolute level."""
    y, x = POSITION[peak]
    support = set()
    falling = set()
    for c in neighbors:
        if delta[c] < 24:
            continue
        dy, dx = POSITION[c][0] - y, POSITION[c][1] - x
        support.add((dy, dx))
        # Compare with the next electrode on the same ray, when available.
        r, col = y + 2 * dy, x + 2 * dx
        if 0 <= r < 14 and 0 <= col < 10:
            outer = GRID[r * 10 + col]
            if not shifts[outer] and delta[c] - delta[outer] >= NOISE // 4:
                falling.add((dy, dx))
    return support, falling


def confirm(rule, current, prior, previous):
    peak = current.candidate
    last = prior.candidate if prior else None
    if rule in ("Close", "Grow"):
        return confirm_pairs.confirm(rule, peak, last, previous)
    # Never delay a previously reported position. For a new one, Close
    # requires an eligible candidate nearby on the immediately prior scan.
    if confirm_pairs.confirm("Close", peak, None, previous) is not None:
        return peak.point
    if confirm_pairs.confirm("Close", peak, last, previous) is None:
        return None
    if rule == "Three":
        accept = len(current.support) >= 3
    elif rule == "Wide":
        accept = wide(current.support)
    elif rule == "Falloff":
        accept = wide(current.falling)
    else:
        raise ValueError("unknown shape rule")
    return peak.point if accept else None


def compare(rows):
    scans = list(confirm_pairs.proposals(rows, measure=measure))
    base = list(slow_lifts.track(scans))
    for rule in RULES:
        outputs = list(slow_lifts.track(scans, partial(confirm, rule)))
        false_pairs.verify(base, outputs, rule)
        yield rule, outputs


def uneven(rows, start, profile):
    """Vary the linked rises in 144's Together case, keeping the bottom readings."""
    data = list(rows)
    for j in range(1, 7):
        row = list(rows[start + j])
        # Retain the active subset. Break the equal-height plateau without
        # changing the peak on 62 or turning a quiet electrode into a peak.
        for i, c in enumerate((67, 72, 77), 1):
            if row[c] != -384:
                row[c] -= i * (NOISE // 4)
        if j <= 3:
            # The three lower neighbors see different fractions of the same
            # signal. Extend it around the left edge in the other two cases.
            level = row[57]
            for c, quarters in ((56, 3), (52, 4), (57, 2), (66, 4), (76, 2)):
                if profile == "Row" and c in (66, 76):
                    continue
                row[c] = level * quarters // 4
                if profile == "Band":
                    y, x = POSITION[c]
                    r, col = POSITION[62]
                    row[GRID[(2 * y - r) * 10 + 2 * x - col]] = max(0, row[c] - NOISE // 8)
        data[start + j] = tuple(row)
    return data


def challenges():
    for name, rows, start, end in confirm_pairs.challenges():
        yield name, rows, start, end
        if name == "Together":
            for profile in ("Row", "Band", "Local"):
                yield profile, uneven(rows, start, profile), start, end


def stress():
    return false_pairs.stress(cases=challenges, model=compare)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true", help="run the gesture and lift comparisons")
    if parser.parse_args().controls:
        from lab import confirm_controls
        confirm_controls.main(compare, RULES)
    else:
        for key, counts in stress().items():
            print(*key, dict(counts))
