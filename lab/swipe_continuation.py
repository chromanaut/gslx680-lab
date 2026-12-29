"""Experiment 186. Continue a moving finger without lowering the onset threshold."""

from collections import Counter, defaultdict

from lab import abrupt_retry, reader_comparison, reference_age, swipe_grid
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.confirmed_retry import Confirmed
from lab.coordinates import NOISE, PITCH, THRESHOLD, centroid
from lab.lift_replay import intervals
from lab.margin_probe import predictions
from lab.paths import EXAMPLES
from lab.peaks import NEIGHBORS
from lab.slow_lifts import Output

RULES = ("Peak", "Near", "Motion")
KEEP = 100


def distance(a, b):
    """Largest movement along either axis in upright sensor units."""
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def weak_point(row, rule, origin, previous, step):
    screen = row[:140]
    peak = max(screen)
    if not KEEP <= peak < THRESHOLD:
        return None
    leader = screen.index(peak)
    point = centroid(screen, leader)
    if rule == "Peak":
        return point
    move = distance(previous, point)
    if move > PITCH or max(screen[i] for i in NEIGHBORS[leader]) < NOISE:
        return None
    if rule == "Motion" and (distance(origin, point) < PITCH // 2 or max(move, step) < PITCH // 4):
        return None
    return point


def project(rows, outputs, rule, *, limit=None, accept=None, direction=None):
    """Overlay a single ID on clear reports. With a return check, delay publication one scan."""
    if rule not in RULES:
        raise ValueError("unknown continuation rule")
    if direction is not None and accept is None:
        raise ValueError("direction requires a buffered return check")
    previous = None
    blocked = active = False
    weak = 0
    pending = Output(([], False, False), False, False)
    for row, output in zip(rows, outputs, strict=True):
        points, home, cancel = output.report
        added = False
        # Never resume after a pair, cancel, Home or a surviving second ID.
        # Motion also avoids mixing a recovered position with an uncorrected grid.
        if (home or cancel or len(points) > 1 or (points and points[0][0] != 1)
                or (rule == "Motion" and output.extra)):
            blocked = True
        elif points and weak and accept is not None:
            # The pending point is still private. A rejected return replaces
            # it with a lift and the strong point starts a new motion history.
            target = points[0][1]
            if (not accept(distance(previous, target), previous_row, row)
                    or (direction is not None and not direction(approach, previous, target))):
                pending = Output(([], False, False), True, False)
                previous = None
        elif not points and previous is not None and (limit is None or weak < limit):
            point = weak_point(row, rule, origin, previous, step)
            if point is not None:
                points = [(1, point)]
                added = True
                if accept is not None:
                    approach, previous_row = previous, row
        weak = weak + 1 if added else 0
        down = bool(points or home or cancel)
        if not down:
            blocked = False
        if points and not blocked:
            point = points[0][1]
            if previous is None:
                origin = point
            step = distance(previous, point) if previous is not None else 0
            previous = point
        else:
            previous = None
        current = Output((points, home, cancel), active or down, added)
        if accept is not None:
            current, pending = pending, current
        yield current
        active = down


def swipes():
    for n, (_, frames) in enumerate(swipe_grid.strokes(EXAMPLES / "swipe-grid-a4.log.gz"), 1):
        rows = [f.samples for f in frames]
        original = list(predictions(rows, model=Confirmed()))
        hits = [i for i, f in enumerate(frames) if f.point]
        if hits != [i for i, out in enumerate(original) if out.report[0]]:
            raise ValueError("swipe replay differs from the recorded screen reports")
        for rule in RULES:
            after = list(project(rows, original, rule))
            seen = [i for i, out in enumerate(after) if out.report[0]]
            if seen[0] != hits[0] or after[-1].pulse:
                raise ValueError("changed onset or missing quiet tail")
            yield n, rule, hits, seen, after


def retaps():
    """The older two-row logs bound Peak only. Their missing neighbors preclude Motion."""
    for device in ("a4", "a4lite"):
        trials = list(starts("second-retaps-" + device))[1:]
        for n, (_, frames) in enumerate(trials, 1):
            (tap, _), _ = intervals(frames, n == len(trials))
            lift = next(i for i, f in enumerate(frames) if not f.down)
            # After the first sub-100 scan the original onset threshold applies again.
            release = next((i for i in range(lift, tap) if frames[i].peak < KEEP), tap)
            yield device, n, tap - lift, tap - release


def compare(rows, original, spans, totals):
    for rule in RULES:
        after = list(project(rows, original, rule))
        changed = [i for i, (a, b) in enumerate(zip(original, after, strict=True))
                   if a.report != b.report or a.pulse != b.pulse]
        c = totals[rule]
        c.update(starts=1, scans=len(rows), changed=bool(changed), added=sum(o.bridged for o in after))
        if not changed:
            continue
        before = list(reader_comparison.contacts(original))
        now = list(reader_comparison.contacts(after))
        c.update(jumps=sum(len(e.jumps) for e in now) - sum(len(e.jumps) for e in before),
                 fewer=len(before) - len(now))
        for gesture, left, right in spans:
            c[gesture] += any(left <= i and (right is None or i < right) for i in changed)


def controls():
    totals = defaultdict(lambda: defaultdict(Counter))
    for device in ("a4", "a4lite"):
        for kind, name, n, frames, start in abrupt_retry.paired_captures(device):
            spans = list(reader_comparison.windows(name, n, frames)) if kind == "held" else []
            rows = [f.samples for f in frames]
            original = list(predictions(rows, model=Confirmed()))
            reference_age.audit(frames, original)
            compare(rows, original, spans, totals[kind])
            if kind == "held":
                # Same physical samples with the paired untouched calibration.
                rows = [reference_values(start, f) for f in frames]
                baseline = list(predictions(rows, model=Confirmed()))
                if any(any(o.shifts) for o in baseline):
                    raise ValueError("unexpected correction with untouched calibration")
                compare(rows, baseline, spans, totals["reference"])
    return totals


def main():
    for n, rule, hits, seen, after in swipes():
        end = after[seen[-1]].report[0][0][1]
        print(n, rule, "gaps", len(swipe_grid.gaps(seen)), "later by", seen[-1] - hits[-1], "end", end)
    for device, n, gap, clear in retaps():
        print(device, n, "retap gap", gap, "remaining", clear)
    for kind, rules in controls().items():
        for rule, counts in rules.items():
            print(kind, rule, dict(counts))


if __name__ == "__main__":
    main()
