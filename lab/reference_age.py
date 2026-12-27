"""Experiment 157. How old must the clear reading be for a slow center return?"""

import argparse
from collections import Counter, defaultdict, deque

from lab import slow_approach, slow_lifts
from lab.baseline import starts
from lab.coordinates import THRESHOLD
from lab.drop_coverage import recordings
from lab.live_pairs import RETURN
from lab.onset_baseline import burst
from lab.peaks import NEIGHBORS
from lab.retap_deficit import Correction
from lab.retap_timing import rises


class Earlier:
    """Keep one fallback from the quiet run preceding a gradual approach."""

    def __init__(self, depth, limit):
        if not 1 <= depth <= limit:
            raise ValueError("expected a positive depth within the age limit")
        self.quiet = deque(maxlen=depth)
        self.limit = limit
        self.shifts = self.older = None
        self.age = 0

    def clear_quiet(self):
        self.quiet.clear()

    def remember(self, raw):
        self.quiet.append(raw)
        self.age = len(self.quiet) - 1  # oldest row at the last quiet scan

    def reference(self):
        return self.quiet[0]

    def take(self):
        anchor, self.older = self.older, None
        return anchor

    def collect(self, row, shifts):
        """Advance the quiet history and return a peak eligible for a fallback."""
        raw = row[:140]
        contact = max(row) >= THRESHOLD  # includes Home
        if shifts != self.shifts or contact:
            self.older = None
            self.clear_quiet()
            self.shifts = shifts
            if contact:
                return None
        peak = max(range(140), key=lambda c: raw[c] + shifts[c])
        level = raw[peak] + shifts[peak]
        if level < slow_approach.LIMIT:
            self.older = None
            self.remember(raw)
            return None

        # The first sample in [116, 180) must be on a shifted cell.
        if len(self.quiet) == self.quiet.maxlen and shifts[peak] and level < THRESHOLD:
            self.older = self.reference()
        self.clear_quiet()
        if self.older is None:
            return None
        self.age += 1
        if self.age > self.limit:
            self.older = None
        elif level >= THRESHOLD:
            return peak
        return None

    def __call__(self, row, shifts, anchor):
        peak = self.collect(row, shifts)
        if peak is not None:
            # Preserve a passing Wait decision. A successful retry consumes
            # the fallback, leaving continuation and release to the usual rule.
            if slow_approach.supported(row, shifts, anchor, peak):
                self.older = None
            elif slow_approach.supported(row, shifts, self.older, peak):
                anchor = self.take()
        return anchor


def replay(rows, depth=None, limit=32):
    """None is the live program, zero is Wait and positive depths add a fallback."""
    history = Earlier(depth, limit) if depth else None
    rule = "Current" if depth is None else "Wait"
    proposals = slow_lifts.proposals(rows, rule, history=history, model=Correction(18))
    return list(slow_lifts.track(proposals))


def support(row, shifts, anchor):
    """Report the four rises used for admission, including independent support."""
    peak = max(range(140), key=lambda c: row[c] + shifts[c])
    delta = rises(range(140), row[:140], anchor[:140])
    neighbors = NEIGHBORS[peak]
    ordered = sorted((delta[c] for c in neighbors), reverse=True)
    free = max((delta[c] for c in neighbors if not shifts[c]), default=None)
    return delta[peak], ordered[1], ordered[2], free


def shortest(frames, limit=32):
    """Diagnostic only. Try every recent quiet sample at each corrected crossing."""
    model = Correction(18)
    quiet = deque()
    last = None
    best = None
    for i, f in enumerate(frames):
        row, shifts = f.samples, model.shift
        model.report(f.scan, row)
        if last != shifts or max(row) >= THRESHOLD:
            quiet.clear()
            last = shifts
        if not model.paused or not any(shifts) or max(row) >= THRESHOLD:
            continue
        while quiet and f.scan - quiet[0].scan > limit:
            quiet.popleft()
        peak = max(range(140), key=lambda c: row[c] + shifts[c])
        level = row[peak] + shifts[peak]
        if level < slow_approach.LIMIT:
            quiet.append(f)
        if i >= RETURN and level >= THRESHOLD:
            for old in reversed(quiet):
                age = f.scan - old.scan
                if best and age >= best[0]:
                    break
                if slow_approach.supported(row, shifts, old.samples[:140], peak):
                    best = age, old.scan, f.scan, support(row, shifts, old.samples)
                    break
    return best


def sweep(frames):
    """Measure the marked A4 return from the cue through final release."""
    rows = [f.samples for f in frames]
    for depth in (None, 0, *range(1, 13)):
        outputs = replay(rows, depth)
        audit(frames, outputs)
        points = [f.scan for f, out in zip(frames[RETURN:], outputs[RETURN:], strict=True)
                  if out.report[0]]
        active = {f.scan for f in frames[RETURN:] if f.down}
        hits = len(active.intersection(points))
        yield depth, (points[0], points[-1]) if points else None, hits, len(points) - hits


def false_holds(depth):
    for neighbor in (144, 220):
        rows = burst([(0,) * 141] * 21, 1, neighbor=neighbor)
        yield sum(bool(out.report[0]) for out in replay(rows, depth)[9:])


def paired_captures(device):
    for kind, name, n, frames, start in recordings(device):
        if kind != "reference":
            yield kind, name, n, frames, start
    if device == "a4":
        for kind, name in (("idle", "margin-idle"), ("held", "margin-lifts")):
            for n, (start, frames) in enumerate(list(starts(name + "-a4"))[1::2], 1):
                yield kind, name, n, frames, start


def captures(device):
    for kind, name, n, frames, _ in paired_captures(device):
        yield kind, name, n, frames


def audit(frames, outputs):
    """Check release behavior independently of agreement with the reference."""
    previous = False
    counts = Counter()
    for f, out in zip(frames, outputs, strict=True):
        points, home, cancel = out.report
        if home or cancel or out.pulse != bool(previous or points):
            raise ValueError(f"unexpected Home, cancellation or pulse on scan {f.scan}")
        counts["release"] += previous and not points
        previous = bool(points)
        counts["clear"] += bool(points) and f.peak < THRESHOLD
        counts["active"] += bool(points) and f.peak >= THRESHOLD
    if previous or outputs[-1].pulse:
        raise ValueError("missing quiet tail")
    return counts


def controls(device):
    for kind, name, n, frames in captures(device):
        rows = [f.samples for f in frames]
        wait = replay(rows, 0)
        for depth in (0, 3, 10, 11):
            outputs = replay(rows, depth) if depth else wait
            counts = audit(frames, outputs)
            counts["changed"] = sum(a != b for a, b in zip(outputs, wait, strict=True))
            yield kind, name, n, depth, counts


def run_controls():
    for device in ("a4", "a4lite"):
        totals = defaultdict(Counter)
        for kind, name, n, depth, counts in controls(device):
            totals[kind, depth].update(counts)
            totals[kind, depth]["runs"] += 1
            if counts["changed"] or counts["clear"]:
                print(device, name, n, depth, counts)
        for key, counts in totals.items():
            print(device, *key, counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true", help="check all full-length idle and held starts")
    args = parser.parse_args()
    if args.controls:
        run_controls()
        return
    start, frames = list(starts("margin-lifts-a4"))[1]
    print("Shortest age, reference, report, rises", shortest(frames))
    print("Depth, report endpoints, reference hits, outside reference")
    for depth, span, hits, outside in sweep(frames):
        print({None: "Live", 0: "Wait"}.get(depth, depth), span, hits, outside)
    # On this trial the correction table is fixed before the approach.
    if start.decision + 1 >= frames[RETURN].scan:
        raise ValueError("expected settled corrections before return")
    samples = {f.scan: f.samples for f in frames}
    for anchor, scan in ((558, 576), (558, 579), (551, 574), (550, 571)):
        print("Reference, scan, rises", anchor, scan,
              support(samples[scan], start.rule.shift, samples[anchor]))
    for depth in (None, 0, 3, 10, 11):
        print("False hold scans", depth, *false_holds(depth))


if __name__ == "__main__":
    main()
