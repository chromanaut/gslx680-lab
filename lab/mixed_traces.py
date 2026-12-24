"""Experiment 132. Keep a simulated startup error fixed through joins and lifts."""

from collections import Counter
from functools import partial
from itertools import groupby

from lab import mixed_peaks, peak_support
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD
from lab.distant_probe import grid
from lab.ids import RECORDINGS
from lab.local_noise import samples
from lab.peaks import NEIGHBORS, local_peaks, screen
from lab.rise_tracking import predictions
from lab.tracking import assign, distance2


RULES = ("Current", "Independent", "Track")
PREFIX = 6


def tracked(rows, *, reference=None, continuation=None):
    return list(predictions(rows, recovered_points=partial(peak_support.select, "Separate"),
                            mixed_point=partial(mixed_peaks.candidate, "Independent"),
                            track_pair=True, mixed_reference=reference, continuation=continuation))


def traces():
    """Do not split a continuous gesture at the arrival or departure of a finger."""
    for name in RECORDINGS:
        indexed = enumerate(row[-1] for row in samples(name))
        for active, group in groupby(indexed, key=lambda item: bool(local_peaks(item[1]))):
            if active:
                indices, rows = zip(*group)
                yield f"{name}/{indices[0]}", rows
    for n, (start, frames) in enumerate(list(starts("distant-movement-a4lite"))[1::2], 1):
        yield f"96/{n}", [reference_values(start, f) for f in frames]


def footprints(rows):
    """Mask one neighborhood at a time, using the sixth pair or single sample."""
    pairs = [row for row in rows if len(local_peaks(row)) == 2]
    for row in (pairs or rows)[5:]:
        masks = [{i for i in (peak, *NEIGHBORS[peak]) if row[i] >= THRESHOLD}
                 for peak in local_peaks(row)]
        # A light swipe may need more samples to span two cells.
        if masks and all(len(mask) >= 2 for mask in masks):
            return masks
    raise ValueError("no usable two-cell footprint")


def masked(rows, mask, depth=768):
    """Pause with Home, learn a fixed drop, replay the whole trace, then lift."""
    drop = tuple(-depth if c in mask else 0 for c in range(141))
    return shifted(rows, drop)


def shifted(rows, drop):
    body = [tuple(v + d for v, d in zip(row, drop, strict=True)) for row in rows]
    return [grid(contact=(140,))] + [drop] * 5 + body + [drop, drop]


def compare(data):
    current = mixed_peaks.replay(data, "Current")
    independent = mixed_peaks.replay(data, "Independent")
    track = tracked(data)
    for a, b, c in zip(current, independent, track, strict=True):
        if not (a[1:] == b[1:] == c[1:] and a.report[1:] == b.report[1:] == c.report[1:]):
            raise ValueError("recovery, Home, cancellation or interrupt changed")
        if len(a.report[0]) == 1:
            point = a.report[0][0][1]
            for result in (b, c):
                if point not in dict(result.report[0]).values():
                    raise ValueError("lost the original position")
    if track[-1].pulse or track[-1].report[0] or track[-2].report[0]:
        raise ValueError("activity after release")
    return dict(zip(RULES, (current, independent, track), strict=True))


def follow(previous, row):
    points = screen(row)[1]
    labels = assign(previous, points)
    if labels is None:
        raise ValueError("ambiguous unmasked tracking")
    return dict(zip(labels, points, strict=True))


def match(reference, reported):
    """Map each reported ID to its closest unmasked finger on the same sample."""
    result = {}
    for label, point in reported:
        distances = {k: distance2(v, point) for k, v in reference.items()}
        if not distances or len(set(distances.values())) != len(distances):
            raise ValueError("missing or tied reference")
        result[label] = min(distances, key=distances.get)
    if len(reference) == 2 and len(set(result.values())) != len(result):
        raise ValueError("both reports matched the same member of a pair")
    return result


def missed(raw, shifts, clear):
    """Would a perfect pre-touch reference alone rescue the missing peak?"""
    corrected = [v + s for v, s in zip(raw, shifts, strict=True)]
    if len(local_peaks(raw)) != 1:
        raise ValueError("expected one raw point for a missed pair")
    if len(local_peaks(corrected)) < 2:
        return "one corrected peak"
    accepted = mixed_peaks.admitted(raw, shifts, clear[:140])
    if mixed_peaks.unique(accepted, "Independent") is None:
        return "insufficient support"
    return "passes with clean reference"


def score(rows, data, results, *, diagnose=False, offset=PREFIX):
    counts = Counter()
    previous = {}
    reference = {}
    for i, row in enumerate(rows, offset):
        reference = follow(reference, row)
        points, _, cancel = results[i].report
        labels = match(reference, points)
        counts["switches"] += sum(k in previous and previous[k] != v for k, v in labels.items())
        counts["cancels"] += cancel
        if len(reference) == 2:
            if len(points) == 2 and not counts["pairs"]:
                counts["delayed" if counts["reference"] else "immediate"] += 1
                counts["delay samples"] += counts["reference"]
            counts["pairs"] += len(points) == 2
            counts["reference"] += 1
            if diagnose and not cancel and len(points) < 2:
                counts[missed(data[i], results[i - 1].shifts, data[offset - 1])] += 1
        elif reference:
            counts["single"] += 1
            counts["single reported"] += len(points) == 1
            raw = len(local_peaks(data[i]))
            counts["single raw"] += raw == 1
            if len(points) == 2:
                counts["raw split" if raw == 2 else "added split"] += 1
        previous = labels
    if counts["reference"] and not counts["pairs"]:
        counts["never"] += 1
    return counts


def inputs():
    for name, rows in traces():
        masks = footprints(rows)
        cases = [(sorted(mask), masked(rows, mask)) for mask in masks]
        if name.startswith("96/"):
            # Include the weaker cells surrounding the held finger too.
            cases.append(("full", shifted(rows, tuple(-v for v in rows[5]))))
        for mask, data in cases:
            yield name, mask, rows, data


def trials():
    for name, mask, rows, data in inputs():
        variants = compare(data)
        scores = {rule: score(rows, data, frames, diagnose=rule == "Track")
                  for rule, frames in variants.items()}
        yield name, mask, scores


def onset(channel, *, inject):
    """Revisit the three admissions in sample 549 with the surrounding gesture."""
    rows = [row[-1] for row in samples("local-touch")[548:711]]
    data = masked(rows, (0, channel), depth=384)
    if inject:
        sample = list(data[PREFIX + 1])
        sample[channel] = -140
        data[PREFIX + 1] = tuple(sample)
    return tracked(data)[PREFIX:]


def main():
    totals = {}
    print("Trace, mask, then pairs/switches/splits for", *RULES)
    for name, mask, scores in trials():
        group = "full" if mask == "full" else "flat"
        print(name, mask, *(f"{s['pairs']}/{s['switches']}/{s['raw split'] + s['added split']}"
                            for s in scores.values()))
        for rule, counts in scores.items():
            totals.setdefault((group, rule), Counter()).update(counts)
    for key, counts in totals.items():
        print(*key, counts)
    for c in (57, 73, 77):
        print("local-touch", c, "contact counts at 548–550",
              *[[len(p.report[0]) for p in onset(c, inject=inject)[:3]] for inject in (False, True)])


if __name__ == "__main__":
    main()
