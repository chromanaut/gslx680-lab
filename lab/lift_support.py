"""Experiment 66. Stress the support check after a retry has already qualified."""

from statistics import median
from typing import NamedTuple

from lab.baseline import starts
from lab.coordinates import GRID, NOISE, THRESHOLD
from lab.lift_rebound import replay
from lab.paths import EXAMPLES
from lab.view import load


# Channel 63 is right of 67, 77 is above it. Rotate that pair around the
# light hold's measured peak. Never choose neighbors by signal strength.
CENTER = 72
INDEX = GRID.index(CENTER)
RING = tuple(GRID[INDEX + step] for step in (1, -10, -1, 10))
PAIRS = tuple(zip(RING, RING[1:] + RING[:1]))
IDLE = ("common-idle", "local-idle", "two-finger-idle")
LIGHT = ("common-touch", "local-touch")


class Case(NamedTuple):
    pair: tuple[int, int]
    accepted: tuple[bool, bool, bool, bool]
    peak: int
    relative: int


def calibration():
    """Keep both banks of the actual trial-four residuals, in 67/63/77 order."""
    start, frames = list(starts("second-retaps-a4"))[4]
    result = replay(frames, 32)
    if result.shifts[7] < THRESHOLD:
        raise ValueError("expected a confirmed shift large enough to report a rebound")
    return [tuple(bank[i] - result.shifts[i] for i in (7, 3, 17)) for bank in start.offsets]


def grids(name):
    rows = load(EXAMPLES / f"{name}.log.gz")
    for t, *_, tag, delta in rows:
        if tag != "C":
            raise ValueError("expected a full coordinate recording")
        if name in LIGHT:
            if not 7 <= t < 11:
                continue
            if delta[CENTER] != max(delta[:140]):
                raise ValueError("unexpected light hold peak")
        elif max(delta[:140]) >= THRESHOLD:
            raise ValueError("active screen in idle recording")
        yield delta


def checks(a, b, background):
    """Compare one witness vs two, with and without a common-mode estimate."""
    high, low = max(a, b), min(a, b)
    one = high >= 32
    relative = high - background >= 32
    return (one, one and low >= -NOISE,
            relative, relative and low - background >= -NOISE)


def samples(grids, banks, *, idle=False, broad=0, local=(0, 0)):
    """Inject a screen-wide rise or a local rise at one or both witnesses."""
    for delta in grids:
        if idle and max(delta[:140]) + broad >= THRESHOLD:
            raise ValueError("broad injection alone would trigger the screen")
        for x, y in PAIRS:
            # Estimate background outside the entire simulated triplet.
            background = broad + median(v for j, v in enumerate(delta[:140])
                                        if j not in (CENTER, x, y))
            for center, right, above in banks:
                # On idle the candidate rebounds to raw zero. On a light hold
                # check that it would be active if the correction were allowed.
                if not idle and delta[CENTER] - center < THRESHOLD:
                    raise ValueError("light sample below threshold even with correction")
                a = delta[x] - right + broad + local[0]
                b = delta[y] - above + broad + local[1]
                if idle and max(a, b) >= THRESHOLD:
                    raise ValueError("injected witness alone would trigger the screen")
                yield Case((x, y), checks(a, b, background), max(a, b), max(a, b) - background)


def counts(cases):
    return [sum(column) for column in zip(*(c.accepted for c in cases))]


def report(label, cases):
    totals = counts(cases)
    print(f"{label}: {len(cases)} cases, accepted {totals}")


def main():
    banks = calibration()
    print("Residuals (67, 63, 77):", banks)
    print("Accepted: one, two, relative one, relative two")
    quiet = [d for name in IDLE for d in grids(name)]
    light = []
    for name in LIGHT:
        cases = list(samples(grids(name), banks))
        light.extend(cases)
        for pair in PAIRS:
            report(f"{name} {pair}", [c for c in cases if c.pair == pair])
    report("light", light)
    idle = list(samples(quiet, banks, idle=True))
    report("idle rebound", idle)
    print(f"Raw strongest witness: idle max {max(c.peak for c in idle)}, "
          f"light min {min(c.peak for c in light)}")
    print(f"Relative strongest witness: idle max {max(c.relative for c in idle)}, "
          f"light min {min(c.relative for c in light)}")
    for rise in (NOISE, 2 * NOISE):
        report(f"broad +{rise}", list(samples(quiet, banks, idle=True, broad=rise)))
        for local in ((rise, 0), (0, rise), (rise, rise)):
            report(f"local {local}", list(samples(quiet, banks, idle=True, local=local)))


if __name__ == "__main__":
    main()
