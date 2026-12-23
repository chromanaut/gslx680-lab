"""Experiment 131. Preserve one raw point while checking for a masked finger."""

from collections import Counter
from functools import partial

from lab import live_pairs, peak_support
from lab.baseline import starts
from lab.coordinates import NOISE, THRESHOLD, centroid
from lab.ids import RECORDINGS
from lab.local_noise import samples
from lab.peaks import NEIGHBORS, local_peaks
from lab.retap_timing import rises
from lab.rise_tracking import predictions, recordings
from lab.single_recovery import Single


RULES = ("Current", "Continue", "Separate", "Independent", "Disjoint")


def admitted(raw, shifts, anchor, *, continuation=False):
    """Decide which masked peaks have support alongside the raw peak."""
    leader, = local_peaks(raw)
    levels = [v + s for v, s in zip(raw, shifts, strict=True)]
    peaks = local_peaks(levels)
    patch = {leader, *NEIGHBORS[leader]}
    # The visible finger can move one cell after correction. Exclude
    # both neighborhoods when looking for independent evidence.
    matches = patch.intersection(peaks)
    if len(peaks) < 2 or len(matches) != 1 or (continuation and len(peaks) != 2):
        return {}
    counterpart, = matches
    occupied = patch.union(NEIGHBORS[counterpart])
    delta = rises(range(140), raw[:140], anchor)
    accepted = {}
    for peak in peaks:
        if peak in patch or not shifts[peak] or raw[peak] >= THRESHOLD:
            continue
        rules = set(peak_support.supported(leader, peak, shifts, delta))
        near = NEIGHBORS[peak]
        independent = any(delta[c] >= NOISE and c not in occupied for c in near)
        if continuation and independent and "Three" in rules:
            # Experiment 134 can waive the unshifted-neighbor requirement
            # only for a candidate that will be checked against an existing ID.
            accepted[peak] = {"Continue"}
        if "Separate" not in rules:
            continue
        accepted.setdefault(peak, set()).add("Separate")
        if independent:
            accepted[peak].add("Independent")
        if occupied.isdisjoint(near):
            accepted[peak].add("Disjoint")
    return accepted


def unique(accepted, rule):
    peaks = [p for p, rules in accepted.items() if rule in rules]
    return peaks[0] if len(peaks) == 1 else None


def candidate(rule, raw, shifts, anchor, previous):
    """Called only for one visible peak after an interrupted calibration."""
    if anchor is None or (rule == "Continue" and len(previous) != 2):
        return None
    check = "Independent" if rule == "Continue" else rule
    peak = unique(admitted(raw, shifts, anchor), check)
    if peak is None:
        return None
    levels = [v + s for v, s in zip(raw, shifts, strict=True)]
    return centroid(levels, peak)


def replay(rows, rule):
    if rule not in RULES:
        raise ValueError("unknown mixed-contact rule")
    mixed = None if rule == "Current" else partial(candidate, rule)
    return list(predictions(rows, recovered_points=partial(peak_support.select, "Separate"),
                            mixed_point=mixed))


def held_rounds():
    runs = list(starts("secondary-pairs-a4lite"))
    return enumerate(runs[1::2], 1)


def trials():
    for n, (start, frames) in held_rounds():
        rows = [f.samples for f in frames]
        yield n, start, frames, {rule: replay(rows, rule) for rule in RULES}


def mixed_inputs(rows):
    """Only perturb single contacts where no second corrected peak exists."""
    model = Single(tuple(range(141)), 16)
    for scan, raw in enumerate(rows, 17):
        shifts = model.shift
        result = model.report(scan, raw)
        if not (model.paused and result.ordinary and any(shifts) and model.reference.anchor is not None):
            continue
        peaks = local_peaks(raw)
        levels = [v + s for v, s in zip(raw, shifts, strict=True)]
        if len(peaks) == 1 and len(local_peaks(levels)) == 1:
            yield scan, raw, shifts, model.reference.anchor, peaks[0]


def spikes(inputs, *, synthetic=False):
    """Add one isolated 180-unit peak for a single decision, as in experiment 127."""
    for scan, raw, shifts, anchor, leader in inputs:
        if sum(bool(s) for s in shifts) >= 12:
            continue
        for c in range(140):
            if shifts[c] or c == leader or c in NEIGHBORS[leader]:
                continue
            changed, applied, clear = map(list, (raw, shifts, anchor))
            changed[c], applied[c], clear[c] = -140, 320, -384
            if synthetic:
                # Two shifts are the minimum after a screen lift. Put the
                # second one at rest away from both neighborhoods.
                quiet = next(k for k in (0, 9, 130, 139)
                             if k not in (leader, c) and k not in NEIGHBORS[leader]
                             and k not in NEIGHBORS[c] and raw[k] < THRESHOLD)
                changed[quiet], applied[quiet], clear[quiet] = -384, 320, -384
            accepted = admitted(changed, applied, clear)
            yield scan, c, {rule for rule in RULES[2:] if unique(accepted, rule) == c}


def masked_pairs():
    """Leave either measured maximum visible and mask the other active cells."""
    for name in RECORDINGS:
        for *_, row in samples(name):
            peaks = local_peaks(row)
            if len(peaks) != 2:
                continue
            for visible, hidden in (peaks, peaks[::-1]):
                mask = {c for c, v in enumerate(row[:140]) if v >= THRESHOLD and c != visible}
                if not 2 <= len(mask) <= 12:
                    raise ValueError("pair outside the correction budget")
                anchor = tuple(-768 if c in mask else 0 for c in range(140))
                shifts = [768 - NOISE if c in mask else 0 for c in range(141)]
                raw = [v + a for v, a in zip(row, (*anchor, 0), strict=True)]
                if local_peaks(raw) != [visible]:
                    raise ValueError("expected just one visible peak")
                yield name, hidden, admitted(raw, shifts, anchor)


def single_shapes(name):
    """Isolate ordinary one-peak samples with a synthetic zero reference."""
    for i, row in enumerate(samples(name)):
        raw = row[-1]
        peaks = local_peaks(raw)
        if len(peaks) == 1:
            yield i, raw, (0,) * 141, (0,) * 140, peaks[0]


def recorded_inputs():
    for name, rows in recordings():
        yield name, mixed_inputs(rows)
    for n, (_, frames) in held_rounds():
        yield f"130/{n}", mixed_inputs(f.samples for f in frames)


def spike_counts(*, synthetic=False):
    counts = Counter()
    admitted_spikes = []
    sources = ((name, single_shapes(name)) for name in RECORDINGS) if synthetic else recorded_inputs()
    for name, inputs in sources:
        for scan, c, rules in spikes(inputs, synthetic=synthetic):
            counts["trials"] += 1
            counts.update(rules)
            if "Independent" in rules:
                admitted_spikes.append((name, scan, c))
    return counts, admitted_spikes


def pair_counts():
    counts = Counter()
    for _, hidden, accepted in masked_pairs():
        counts["trials"] += 1
        for rule in RULES[2:]:
            picked = unique(accepted, rule)
            if picked is not None:
                if picked != hidden:
                    raise ValueError("admitted a different peak from the masked contact")
                counts[rule] += 1
    return counts


def main():
    print("Round, reference pairs, then reported pairs/drops for", *RULES)
    for n, start, frames, variants in trials():
        counts = [live_pairs.compare(start, frames, result) for result in variants.values()]
        print(n, counts[0]["reference"], *(f"{c['pairs']}/{c['drops']}" for c in counts))
    print("Masked pairs", pair_counts())
    for synthetic, label in ((False, "recorded history"), (True, "isolated shapes")):
        counts, accepted = spike_counts(synthetic=synthetic)
        print("Spikes with", label, counts)
        for case in accepted:
            print("Independent accepted", *case)


if __name__ == "__main__":
    main()
