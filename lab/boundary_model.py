"""Slide a four-scan pulse across calibration and score a later tap at the same spot."""

from collections import Counter
from itertools import groupby, product

from lab import baseline
from lab.coordinates import THRESHOLD


BASELINES = (32, 16, 8)
REPORTS = 24
REPEAT = 16  # zero-based report index
STRENGTHS = ((400, 400), (220, 220), (400, 220))
OFFSETS = range(-4, 2)


def residuals(rows, samples, offset, first, again, *, paired=False):
    # End all calibration windows at the same point in the same idle trace.
    # Channel 67 is the eighth electrode in the two recorded rows (60–79).
    length = 2 * samples + REPORTS
    if len(rows) < length or samples not in BASELINES or offset not in OFFSETS:
        raise ValueError("need a complete baseline and a supported pulse onset")
    signal = []
    for i, row in enumerate(rows[-length:], -2 * samples):
        value = row[7]
        if offset <= i < offset + 4:
            value += first
        if REPEAT <= i < REPEAT + 4:
            value += again
        signal.append((value,))
    # A fresh integer mean per bank cancels the original integer baseline.
    return [row[0] for row in baseline.replay(signal, samples, paired=paired)]


def responses(values):
    """A contiguous run above threshold counts as one contact, even if shortened."""
    def count(section):
        return sum(down for down, _ in groupby(v >= THRESHOLD for v in section))

    return count(values[:REPEAT]), count(values[REPEAT:])


def compare(traces):
    """Pair all settings on each shared alignment, keeping repeated windows separate."""
    first_end = 2 * max(BASELINES) + REPORTS
    last_end = min(map(len, traces), default=0)
    if last_end < first_end:
        raise ValueError("no shared window for all baseline lengths")
    for (first, again), samples, offset in product(STRENGTHS, BASELINES, OFFSETS):
        windows = []
        for end in range(first_end, last_end + 1):
            pairs = [responses(residuals(rows[:end], samples, offset, first, again)) for rows in traces]
            initial, repeated = zip(*pairs)
            windows.append((Counter(initial), Counter(repeated)))
        yield (first, again, samples, offset), windows


def summary(traces):
    def span(values):
        return f"{min(values)}–{max(values)}"

    yield f"Counts per {len(traces)} traces, min–max across alignments"
    yield "First  Repeat  Samples/bank  Onset  Single first  Single repeat  Missed repeat  Split repeat"
    for (first, again, n, offset), windows in compare(traces):
        initial, repeated = zip(*windows)
        a = span([c[1] for c in initial])
        b = span([c[1] for c in repeated])
        missed = span([c[0] for c in repeated])
        split = span([sum(count for n, count in c.items() if n > 1) for c in repeated])
        yield f"{first:5}  {again:6}  {n:12}  {offset:+5}  {a:>12}  {b:>13}  {missed:>13}  {split:>12}"


if __name__ == "__main__":
    for name in ("combined-idle", "lite-combined-idle"):
        print(name)
        print(*summary(baseline.idle_trials(name)), sep="\n")
