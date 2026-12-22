"""Experiment 111. Move measured Lite retaps next to four stable scans."""

from typing import NamedTuple

from lab.centered_retaps import Sample, shorten
from lab.coordinates import THRESHOLD
from lab.four_scan import proposal
from lab.four_scan_rise import replay, witness
from lab.guarded_retaps import grid_placements
from lab.held import band_start
from lab.retap_coverage import Band


class Result(NamedTuple):
    delay: int | None  # scans from the first opportunity to the tap, None if blocked
    taps: tuple[str, str, str]  # ordinary five, rise only, rise plus level
    early: tuple[int, int, int]
    late: tuple[int, int, int]
    level: float | None


def join(start, frames, lift, begin):
    """Find the earliest stable four-scan prefix on the tap's original bank."""
    for pos in range(lift + 4 + (begin - lift) % 2, begin, 2):
        if proposal(start, frames[pos - 4:pos]):
            return shorten(frames, begin - pos)
    raise ValueError("no bank-matched four-scan window")


def crop(placement, frames):
    """Select the recorder's four rows from placement alone. Keep Home."""
    first = band_start([f.point[1] for f in placement[-16:]])
    band = Band(tuple(range(first, first + 40)) + (140,), 40)
    return band, [Sample(f.scan, tuple(f.samples[c] for c in band.channels)) for f in frames]


def score(start, frames, lift, begin, end):
    decision = proposal(start, frames[:begin])
    delay = level = None
    if decision is None:
        if not any(max(f.samples[:start.width]) >= THRESHOLD for f in frames[:lift]):
            raise ValueError("missing proposal without earlier screen activity")
    else:
        i, amounts = decision
        delay = begin - i - 1
        if delay == 0:
            channels = start.channels[:start.width]
            shifts = dict(zip(channels, amounts, strict=True))
            raw = dict(zip(channels, frames[begin].samples[:start.width], strict=True))
            if max(raw[c] + shifts[c] for c in channels) >= THRESHOLD:
                level = witness(raw, shifts, frames[i].samples[:start.width])

    reports = replay(start, frames)
    if any(any(r.home) for r in reports):
        raise ValueError("unexpected Home")
    screens = [r.screen for r in reports]
    taps = tuple("".join("x" if down else "." for down in row[begin:end]) for row in screens)
    return Result(delay, taps, tuple(sum(row[lift:begin]) for row in screens),
                  tuple(sum(row[end:]) for row in screens), level)


def trials():
    """Keep the whole history first, then isolate the four scans to test onset alone."""
    for placement, (exp, n, start, frames, _, lift, (begin, end)) in grid_placements():
        if begin == end:
            continue
        short, first, stop = join(start, frames, lift, begin)
        for label, data, release, a, b in (
                ("Recorded", frames, lift, begin, end),
                ("Short", short, lift, first, stop),
                ("Isolated", short[first - 4:], 0, 4, 4 + end - begin)):
            grid = score(start, data, release, a, b)
            band = score(*crop(placement, data), release, a, b)
            yield label, exp, n, a - release, grid, band


def totals(results):
    """For each rule count missed, partial and complete taps plus active scans."""
    for column in zip(*(r.taps for r in results), strict=True):
        missed = sum("x" not in tap for tap in column)
        full = sum("." not in tap for tap in column)
        yield missed, len(column) - missed - full, full, sum(tap.count("x") for tap in column)


def main():
    rows = list(trials())
    print("Each view: delay (None if blocked), Five / Rise / Level, onset neighbor")
    for label in ("Recorded", "Short", "Isolated"):
        group = [row for row in rows if row[0] == label]
        for _, exp, n, gap, grid, band in group:
            print(label, exp, n, "gap", gap, "grid", grid.delay, *grid.taps, grid.level,
                  "band", band.delay, *band.taps, band.level)
        for name, results in zip(("Grid", "Band"), zip(*(r[4:] for r in group), strict=True)):
            print(name, "missed, partial, full, scans", *totals(results))
            print("Early", *map(sum, zip(*(r.early for r in results), strict=True)),
                  "late", *map(sum, zip(*(r.late for r in results), strict=True)))


if __name__ == "__main__":
    main()
