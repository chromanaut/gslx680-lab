"""Experiment 146. Replay recorded noise and single fingers beside a fixed bottom hold."""

from collections import Counter
from typing import NamedTuple

from lab import bank_replay, clear_history, pair_shape, slow_approach
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD
from lab.local_noise import samples
from lab.peaks import NEIGHBORS, local_peaks
from lab.retap_rises import checks
from lab.retap_timing import rises
from lab.slow_lifts import region


# After the startup hold has lifted on both devices, before every retap.
PREFIX = 400


class Case(NamedTuple):
    device: str
    donor: int
    source: str
    bottom: bool
    rows: list
    expected: list[bool]


def sources(device, rounds):
    """Use the matching untouched bank for the full-rate returns."""
    for n, (start, frames) in enumerate(rounds, 1):
        yield f"return/{n}", [(start.index + f.scan, reference_values(start, f))
                             for f in frames[PREFIX:]]
    # Older captures omit bank phase. Stop before Home or the two-finger hold.
    logs = (("common-idle", None), ("common-touch", 414)) if device == "a4" else (
        ("local-idle", None), ("two-finger-idle", None), ("local-touch", 548))
    for name, end in logs:
        recording = samples(name)[:end]
        for phase in (0, 1):
            yield f"{name}/{phase}", [(r[1] + phase, r[-1]) for r in recording]


def cases():
    for device in ("a4", "a4lite"):
        rounds = list(starts("grid-onsets-" + device))[1::2]
        inputs = list(sources(device, rounds))
        for n in (2, 3, 6, 7):
            start, frames = rounds[n - 1]
            prefix = [f.samples for f in frames[:PREFIX]]
            # Use the donor's own bottom tap. Copy only its four lowest rows.
            lower = max((reference_values(start, f)[:40] for f in frames[:PREFIX]), key=max)
            peaks = local_peaks(lower + [0] * 101)
            if len(peaks) != 1 or peaks[0] >= 30:
                raise ValueError("expected an isolated bottom finger")
            for source, body in inputs:
                expected = []
                for _, row in body:
                    peaks = local_peaks(row)
                    if len(peaks) > 1 or max(row[:40]) >= THRESHOLD or row[140] >= THRESHOLD:
                        raise ValueError("expected at most one upper finger")
                    expected.append(bool(peaks))
                if any(expected[-3:]):
                    raise ValueError("missing release tail")
                for bottom in (False, True):
                    data = prefix.copy()
                    for i, (index, row) in enumerate(body):
                        if bottom and i < len(body) - 2:
                            row = lower + list(row[40:])
                        data.append(bank_replay.rebase(row, start, index))
                    if not bottom and source == f"return/{n}" and data != [f.samples for f in frames]:
                        raise ValueError("failed to reproduce donor recording")
                    yield Case(device, n, source, bottom, data, expected)


def score(case, outputs):
    counts = Counter(trials=1)
    previous_bottom = []
    seen = False
    last = active = False
    for i, (down, out) in enumerate(zip(case.expected, outputs[PREFIX:], strict=True)):
        bottom = case.bottom and i < len(case.expected) - 2
        points, home, cancel = out.report
        if home or cancel:
            raise ValueError("unexpected Home or cancellation")
        upper = [label for label, p in points if region(p) == "center"]
        lower = [label for label, p in points if region(p) == "bottom"]
        if len(lower) != int(bottom):
            raise ValueError("bottom contact changed")
        if down and not last:
            counts["holds"] += 1
            seen = False
        if down and upper and not seen:
            counts["seen"] += 1
            seen = True
        if out.pulse != (bool(points) or active):
            raise ValueError("incorrect release pulse")
        active = bool(points)
        counts["samples"] += 1
        counts["expected"] += down
        counts["detected"] += down and bool(upper)
        counts["false"] += len(upper) > int(down)
        counts["pairs"] += len(points) == 2
        counts["late"] += last and not down and bool(upper)
        counts["lifts"] += last and not down
        counts["switches"] += bottom and bool(i) and lower != previous_bottom
        previous_bottom, last = lower, down
    if outputs[-1].pulse or outputs[-2].pulse != case.bottom:
        raise ValueError("unexpected final release")
    return counts


def patterns(cells, shifts, delta):
    """Test the rise and shape together at each shifted cell, even below 180."""
    wide = falling = False
    for c in cells:
        near = sorted((delta[a] for a in NEIGHBORS[c]), reverse=True)
        if not checks(delta[c], near)[1]:
            continue
        eligible = [a for a in NEIGHBORS[c] if not shifts[a]]
        support, outer = pair_shape.directions(c, eligible, shifts, delta)
        wide |= pair_shape.wide(support)
        falling |= pair_shape.wide(outer)
    return wide, falling


def audit(case, outputs, results):
    """Inspect the hypothetical upper contact beside a steady bottom finger."""
    steps = slow_approach.steps(case.rows, "Wait", history=clear_history.History(4, True))
    last = None
    previous = False
    levels = []
    seen = False
    for i, (_, raw, shifts, anchor, paused, ordinary) in enumerate(steps, -PREFIX):
        if i < 0 or i >= len(case.expected) - 2:
            continue
        if case.expected[i]:
            levels.append(max(v + s for v, s in zip(raw[40:140], shifts[40:140], strict=True)))
            seen |= len(outputs[PREFIX + i].report[0]) == 2
            if not case.expected[i + 1] and not seen:
                missed = results.setdefault((case.device, "missed"), Counter())
                missed["holds"] += 1
                missed["without shifts"] += not any(shifts)
                highest = max(levels)
                missed["highest"] = max(highest, missed.get("highest", highest))
            last = i
            previous = False
            continue
        levels.clear()
        seen = False
        phase = "idle" if "idle" in case.source else "other"
        if last is not None and i - last <= 8:
            phase = "lift"
        counts = results.setdefault((case.device, phase), Counter())
        counts["samples"] += 1
        cells = [c for c, shift in enumerate(shifts) if shift]
        if not cells:
            previous = False
            continue
        # Keep the bottom peak's neighborhood separate from every tested cell.
        if not (paused and ordinary and anchor) or min(cells) < 50 or max(cells) >= 140:
            raise ValueError("expected shifted center and visible bottom finger")
        level = max(raw[c] + shifts[c] for c in cells)
        wide, falling = patterns(cells, shifts, rises(range(140), raw[:140], anchor))
        counts["shifted"] += 1
        counts["highest"] = max(level, counts.get("highest", level))
        counts["threshold"] += level >= THRESHOLD
        counts["wide"] += wide
        counts["falloff"] += falling
        counts["before"] += wide and case.expected[i + 1]
        counts["after"] += wide and last == i - 1
        counts["repeat"] += wide and previous
        previous = wide


def totals(inputs):
    results = {}
    noise = {}
    for case in inputs:
        for rule, outputs in pair_shape.compare(case.rows):
            key = case.device, case.bottom, rule
            counts = score(case, outputs)
            results.setdefault(key, Counter()).update(counts)
            if case.bottom and rule == "Wide":
                audit(case, outputs, noise)
    return results, noise


if __name__ == "__main__":
    results, noise = totals(cases())
    for key, counts in noise.items():
        print(*key, dict(counts))
    for key, counts in results.items():
        print(*key, dict(counts))
