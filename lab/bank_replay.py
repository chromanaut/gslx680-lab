"""Experiment 135. Transfer measured held-start offsets to other Lite gestures."""

from collections import Counter

from lab import clear_reference, mixed_peaks, mixed_traces, pair_continuity
from lab.centered_retaps import reference_values
from lab.coordinates import GRID, NOISE
from lab.ids import RECORDINGS
from lab.live_pairs import RETURN
from lab.local_noise import samples
from lab.peaks import local_peaks


RULES = ("Cluster", "Both", "Stable")
LEFT = frozenset(c for j, c in enumerate(GRID) if j % 10 < 5)


def rebase(row, start, index):
    """Subtract the donor offset for the bank that supplied this sample."""
    bank = 0 if index & 1 else 1
    return tuple(v - b for v, b in zip(row, start.offsets[bank], strict=True))


def returns(start, frames):
    return [(start.index + f.scan, reference_values(start, f)) for f in frames[RETURN:]]


def inputs(runs):
    for n, (start, frames) in runs:
        yield n, returns(start, frames)
    for name in RECORDINGS:
        # Older logs supply scan numbers but omit the startup bank index.
        yield name, [(r[1], r[-1]) for r in samples(name)]


def cases():
    runs = list(mixed_peaks.held_rounds())
    for source, body in inputs(runs):
        rows = [row for _, row in body]
        for n, (start, frames) in runs:
            if not start.rule.paused:
                continue
            prefix = [f.samples for f in frames[:RETURN]]
            for phase in ((0, 1) if source in RECORDINGS else (0,)):
                data = prefix + [rebase(row, start, index + phase) for index, row in body]
                if n == source and data != [f.samples for f in frames]:
                    raise ValueError("failed to reconstruct an original start")
                yield n, source, phase, rows, data


def compare(data):
    """Replay independently only when the more permissive fallback can fire."""
    possible = False

    def check(*args):
        nonlocal possible
        if pair_continuity.follow("Stable", *args) is not None:
            possible = True
        # Do not apply the fallback to the Cluster control.
        return None

    base = mixed_traces.tracked(data, reference=clear_reference.Hold("Cluster"), continuation=check)
    # Both requires everything Stable does, plus a fourth strong neighbor.
    # Until the first changed decision, all three histories are identical.
    return {rule: pair_continuity.replay(data, rule) if possible and rule != "Cluster" else base
            for rule in RULES}


def score(rows, data, ps):
    counts = Counter()
    ref, previous = {}, {}
    seen = False
    for i, row in enumerate(rows, RETURN):
        last = ref
        ref = mixed_traces.follow(last, row)
        points, home, cancel = ps[i].report
        if home or cancel:
            raise ValueError("unexpected Home or ambiguous assignment")
        if not ref and points:
            raise ValueError("contact outlasted final lift")
        labels = mixed_traces.match(ref, points)
        counts["switches"] += sum(k in previous and previous[k] != v for k, v in labels.items())
        if len(ref) == 2:
            counts["reference"] += 1
            if len(last) != 2:
                seen = False
                counts["joins"] += 1
                counts["immediate"] += len(points) == 2
            if len(points) == 2:
                counts["pairs"] += 1
                seen = True
            else:
                counts["drops"] += len(previous) == 2
                counts["before join" if not seen else "after join"] += 1
                corrected = [v + s for v, s in zip(data[i], ps[i - 1].shifts, strict=True)]
                peaks = local_peaks(corrected)
                if len(peaks) not in (1, 2):
                    raise ValueError("unexpected corrected peak count on a missed pair")
                counts["one peak" if len(peaks) == 1 else "two peaks"] += 1
        elif len(last) == 2:
            counts["never"] += not seen
        if len(ref) == 1:
            counts["single"] += 1
            counts["missed single"] += not points
            counts["extra"] += len(points) == 2
        if not ref and last and previous and (not ps[i].pulse or i + 1 >= len(ps) or ps[i + 1].pulse):
            raise ValueError("unexpected release timing")
        previous = labels
    if ref or ps[-1].pulse:
        raise ValueError("trace must end in silence")
    return +counts


def trials():
    for n, source, phase, rows, data in cases():
        variants = compare(data)
        if variants["Both"] != variants["Cluster"]:
            raise ValueError(f"combined rule changed donor {n}, source {source}, phase {phase}")
        base = score(rows, data, variants["Cluster"])
        stable = variants["Stable"]
        other = base if stable is variants["Cluster"] else score(rows, data, stable)
        scores = {"Cluster": base, "Both": base, "Stable": other}
        yield n, source, phase, scores


def mirror(row):
    result = list(row)
    for j, c in enumerate(GRID):
        result[c] = row[GRID[j // 10 * 10 + 9 - j % 10]]
    return result


def lifts():
    """Change the lift order by mirroring only the bank-corrected gesture."""
    runs = list(mixed_peaks.held_rounds())
    for source, (start, frames) in runs[2:]:
        body = returns(start, frames)
        lift = 1 + max(i for i, (_, row) in enumerate(body) if len(local_peaks(row)) == 2)
        for left in (False, True):
            for n, (donor, recorded) in runs[3:]:
                data = [f.samples for f in recorded[:RETURN]]
                data.extend(rebase(mirror(row) if left else row, donor, index)
                            for index, row in body)
                yield n, source, left, RETURN + lift, data


def stress():
    counts = Counter()
    for n, source, left, i, data in lifts():
        clean = compare(data)
        group = "left" if left else "right"
        base = clean["Both"]
        if len(base[i - 1].report[0]) != 2:
            counts[group, "no pair"] += 1
            continue
        cells = [c for c in GRID if (c in LEFT) == left and base[i - 1].shifts[c]]
        if not cells or any(len(f.report[0]) != 1 for f in base[i:i + 4]):
            raise ValueError("expected a staggered lift over shifted cells")
        # With the left finger lifted, the rightmost prior ID must survive.
        prior = sorted(base[i - 1].report[0], key=lambda item: item[1][0])
        survivor = prior[1 if left else 0][0]
        if any(f.report[0][0][0] != survivor for f in base[i:i + 4]) or base[-1].pulse:
            raise ValueError("changed survivor ID or missing final silence")
        counts[group, "confirmed"] += 1
        for level in (-NOISE // 4, 0, NOISE // 4):
            disturbed = data.copy()
            for j in range(i, i + 3):
                disturbed[j] = tuple(level if c in cells else v for c, v in enumerate(data[j]))
            for rule, ps in compare(disturbed).items():
                if ps != clean[rule]:
                    raise ValueError(f"changed lift for {rule} on {n}/{source}/{group} at {level}")
            counts[group, "challenges"] += 1
    return counts


def main():
    totals = {}
    for n, source, phase, scores in trials():
        group = "sampled" if source in RECORDINGS else "original" if n == source else "transferred"
        if scores["Both"]["drops"]:
            print("Drops", n, source, phase, scores["Both"])
        for rule, counts in scores.items():
            totals.setdefault((group, rule), Counter()).update(counts)
    for key, counts in totals.items():
        print(*key, counts)
    print("Staggered lifts", stress())


if __name__ == "__main__":
    main()
