"""Experiment 133. Keep a missed first contact out of the mixed-pair reference."""

from collections import Counter
from dataclasses import dataclass

from lab import mixed_peaks, mixed_traces
from lab.coordinates import NOISE, THRESHOLD
from lab.distant_probe import grid
from lab.peaks import NEIGHBORS, local_peaks
from lab.retap_rises import checks
from lab.retap_timing import rises
from lab.rise_probe import proposal, sequence
from lab.rise_tracking import recordings


RULES = ("Track", "Peak", "Margin", "Cluster", "Brief")


@dataclass
class Hold:
    """Only the mixed pair check may look back beyond the ordinary reference."""

    rule: str
    age: int = 0
    active: bool = False
    anchor: tuple[int, ...] | None = None

    def __call__(self, row, shifts, result, ordinary, *, reset_on_release=True):
        released = reset_on_release and self.active and not result.screen
        self.active = result.screen
        if released or self.anchor is None or not any(shifts):
            self.anchor = ordinary
            self.age = 0
        elif not result.screen:
            if (self.rule != "Brief" or self.age < 2) and self.suspect(row, shifts):
                self.age += 1
            else:
                self.anchor = ordinary
                self.age = 0
        else:
            # The normal reference also stays fixed through a visible contact.
            self.age = 0
        return self.anchor

    def suspect(self, row, shifts):
        levels = [a + b for a, b in zip(row[:140], shifts[:140], strict=True)]
        peak = levels.index(max(levels))
        limit = THRESHOLD if self.rule == "Peak" else THRESHOLD - NOISE
        if not shifts[peak] or levels[peak] < limit:
            return False
        if self.rule in ("Peak", "Margin"):
            return True
        delta = rises(range(140), row[:140], self.anchor)
        near = sorted((delta[c] for c in NEIGHBORS[peak]), reverse=True)
        return checks(delta[peak], near)[1]


def replay(data, rule):
    if rule not in RULES:
        raise ValueError("unknown reference rule")
    return mixed_traces.tracked(data, reference=None if rule == "Track" else Hold(rule))


def compare(rows, data):
    """Align reports to the unmasked trace and check exactly which samples change."""
    base = replay(data, "Track")
    paired = [len(local_peaks(row)) == 2 for row in rows]
    prefix = mixed_traces.PREFIX
    for rule in RULES:
        ps = base if rule == "Track" else replay(data, rule)
        counts = mixed_traces.score(rows, data, ps)
        for i, (old, new) in enumerate(zip(base, ps, strict=True)):
            j = i - prefix
            if old != new:
                if not (0 <= j < len(rows) and paired[j] and old[1:] == new[1:]
                        and old.report[1:] == new.report[1:] and len(old.report[0]) == 1
                        and len(new.report[0]) == 2 and old.report[0][0] in new.report[0]):
                    raise ValueError(f"{rule} changed more than a second point at sample {j}")
                check = mixed_traces.missed(data[i], ps[i - 1].shifts, data[prefix - 1])
                if check != "passes with clean reference":
                    raise ValueError("unexpected gain outside the clean-reference comparison")
                counts["added"] += 1
            if (0 < j < len(rows) and paired[j - 1] and paired[j]
                    and len(ps[i - 1].report[0]) == 2 and len(new.report[0]) == 1):
                counts["drops"] += 1
        yield rule, counts


def trials():
    for name, mask, rows, data in mixed_traces.inputs():
        yield name, mask, dict(compare(rows, data))


def histories():
    """Check the mixed decision inputs in a single pass over unmodified starts."""
    for name, rows in recordings():
        yield name, rows
    for n, (_, frames) in mixed_peaks.held_rounds():
        yield f"130/{n}", [f.samples for f in frames]


def audit():
    counts = Counter()
    for name, rows in histories():
        holds = [Hold(rule) for rule in RULES[1:]]
        counts["starts"] += 1

        def check(row, shifts, result, ordinary):
            counts["samples"] += 1
            anchors = [hold(row, shifts, result, ordinary) for hold in holds]
            if result.ordinary and any(shifts) and len(local_peaks(row)) == 1:
                counts["visible"] += 1
                if any(anchor != ordinary for anchor in anchors):
                    raise ValueError(f"changed mixed reference in {name}")
            return ordinary

        ps = mixed_traces.tracked(rows, reference=check)
        if name.startswith("130/"):
            base = mixed_peaks.replay(rows, "Current")
            counts["added"] += sum(len(a.report[0]) == 1 and len(b.report[0]) == 2
                                   for a, b in zip(base, ps, strict=True))
    return counts


def disturbances():
    """A corner touch arrives while a center disturbance gains a delayed neighbor."""
    cells = (62, 67, 72, 77)
    drop = grid(*cells)
    for before, after in ((1, 1), (1, 4), (4, 4)):
        for level in (115, 116, 151, 180, 320):
            for duration in (1, 2, 3, 5):
                for bump in (0, 23, 24, 64):
                    early = proposal(drop, dict.fromkeys(cells[:before], level + NOISE))
                    changes = dict.fromkeys(cells[:after], 384) | {0: 300, 57: bump}
                    join = proposal(drop, changes)
                    trace = sequence(drop, *([early] * duration), join)
                    yield (before, after, level, duration, bump), trace


def stress():
    """Count second points only. Check for premature reports and extra release pulses."""
    accepted = {rule: set() for rule in RULES}
    for case, data in disturbances():
        i = mixed_traces.PREFIX + case[3]
        for rule in RULES:
            ps = replay(data, rule)
            if any(p.report[0] or p.pulse for p in ps[mixed_traces.PREFIX:i]):
                raise ValueError("activity before the corner touch")
            if (not ps[i].report[0] or not ps[i].pulse or not ps[i + 1].pulse
                    or ps[i + 1].report[0] or any(p.pulse for p in ps[i + 2:])):
                raise ValueError("changed corner touch or release")
            if len(ps[i].report[0]) == 2:
                accepted[rule].add(case)
    return accepted


def main():
    totals = {rule: Counter() for rule in RULES}
    for name, mask, scores in trials():
        if scores["Cluster"]["added"]:
            print(name, mask, "pairs/drops", *(f"{s['pairs']}/{s['drops']}" for s in scores.values()))
        for rule, counts in scores.items():
            totals[rule].update(counts)
    cases = stress()
    print("Rule, pairs, drops, immediate joins, disturbed pairs, new disturbed pairs")
    for rule, counts in totals.items():
        print(rule, counts["pairs"], counts["drops"], counts["immediate"],
              len(cases[rule]), len(cases[rule] - cases["Track"]))
    print("Unmodified starts", audit())


if __name__ == "__main__":
    main()
