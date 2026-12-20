"""Move a touch across calibration and score a later tap at the same spot."""

import argparse

from collections import Counter
from itertools import groupby, product

from lab import baseline
from lab.coordinates import THRESHOLD


BASELINES = (32, 16, 8)
REPORTS = 24
REPEAT = 16  # zero-based report index
STRENGTHS = ((400, 400), (220, 220), (400, 220))
OFFSETS = range(-4, 2)
OVERLAPS = (4, 8, 9, 10, 12, 13, 14, 16)
OUTCOMES = ("full", "short", "split", "miss")


def residuals(rows, samples, offset, first, again, *, estimate=baseline.bank_mean, sustained=False):
    # End all calibration windows at the same point in the same idle trace.
    # Channel 67 is the eighth electrode in the two recorded rows (60–79).
    length = 2 * samples + REPORTS
    onsets = range(-16, 1) if sustained else OFFSETS
    if len(rows) < length or samples not in BASELINES or offset not in onsets:
        raise ValueError("need a complete baseline and a supported pulse onset")
    signal = []
    for i, row in enumerate(rows[-length:], -2 * samples):
        value = row[7]
        if offset <= i < (4 if sustained else offset + 4):
            value += first
        if REPEAT <= i < REPEAT + 4:
            value += again
        signal.append((value,))
    # Subtracting a fresh estimate per bank cancels its old integer baseline.
    return [row[0] for row in baseline.replay(signal, samples, estimate=estimate)]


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


def classify(pulse):
    """Distinguish four full scans from a shortened but contiguous contact."""
    if len(pulse) != 4:
        raise ValueError("expected four reports")
    active = [i for i, value in enumerate(pulse) if value >= THRESHOLD]
    if not active:
        return "miss"
    if len(active) == 4:
        return "full"
    return "short" if active[-1] - active[0] + 1 == len(active) else "split"


def overlap_results(traces):
    """Use the same nine alignments as experiment 58, including the release control."""
    if not traces or any(len(rows) != 96 for rows in traces):
        raise ValueError("expected 96-scan idle traces")
    settings = ((32, baseline.bank_mean), (8, baseline.paired_mean), (8, baseline.second_lowest))
    for (samples, estimate), strength, overlap in product(settings, (220, 400), range(17)):
        first, again = Counter(), Counter()
        for rows in traces:
            for end in range(88, 97):
                values = residuals(rows[:end], samples, -overlap, strength, 220,
                                   estimate=estimate, sustained=True)
                if max(values[4:REPEAT] + values[REPEAT + 4:]) >= THRESHOLD:
                    raise ValueError("unexpected activity between or after pulses")
                first[classify(values[:4])] += 1
                again[classify(values[REPEAT:REPEAT + 4])] += 1
        yield (estimate.__name__, strength, overlap), (first, again)


def overlap_summary(traces):
    def counts(c):
        return "/".join(str(c[label]) for label in OUTCOMES)

    yield "Estimator       First  Overlap   First and repeat (full/short/split/miss)"
    for (method, strength, overlap), (first, again) in overlap_results(traces):
        yield f"{method:14}  {strength:5}  {overlap:7}   {counts(first):>15} {counts(again):>15}"


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--overlap", action="store_true", help="hold the first pulse through four reports")
    report = overlap_summary if parser.parse_args().overlap else summary
    for name in ("combined-idle", "lite-combined-idle"):
        print(name)
        print(*report(baseline.idle_trials(name)), sep="\n")
