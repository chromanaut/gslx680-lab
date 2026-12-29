"""Experiment 189. Distinguish a missed release interrupt from an overwritten clear."""

from collections import Counter
from itertools import pairwise, product

from lab import delivery, reader_comparison, swipe_grid, swipe_holdout
from lab.confirmed_retry import Confirmed
from lab.distant_probe import grid
from lab.margin_probe import predictions
from lab.paths import EXAMPLES
from lab.swipe_return import Rule


def timeout_controls():
    for name in ("missing-a4", "missing-a4lite", "taps-missing-a4"):
        events = delivery.load(EXAMPLES / f"delivery-{name}.log.gz")
        clears = [(a, b) for a, b in pairwise(events) if not b.rise]
        yield name, len(clears), max(b.scan - a.scan for a, b in clears), max(b.end - a.end for a, b in clears)


def reads(outputs, *, skip=0):
    """Keep active reports. Read clear at its first available slot after skip lost scans."""
    if skip not in (0, 1):
        raise ValueError("expected zero or one lost clear")
    active = False
    quiet = 0
    for i, out in enumerate(outputs):
        points, home, cancel = out.report
        if points or home or cancel:
            if not out.pulse:
                raise ValueError("missing active interrupt")
            active = True
            quiet = 0
            yield i, out
        elif active:
            if out.pulse != (quiet == 0):
                raise ValueError("expected a pulse on the first clear only")
            if quiet == skip:
                yield i, out
                active = False
            quiet += 1
    if active:
        raise ValueError("no final release read")


def alternate_ids(outputs):
    """Hypothetical: alternate IDs after each published clear, before any lost reads."""
    last = 2
    active = False
    for out in outputs:
        points, home, cancel = out.report
        if home or cancel or len(points) > 1:
            raise ValueError("expected single-finger input")
        if points:
            if not active:
                last = 3 - last
            out = out._replace(report=([(last, points[0][1])], False, False))
        active = bool(points)
        yield out


def observe(outputs, skip=0, alternate=False):
    stream = alternate_ids(outputs) if alternate else outputs
    samples = list(reads(stream, skip=skip))
    return [(samples[c.first][0], c.end) for c in reader_comparison.contacts([o for _, o in samples])]


def boundary(outputs, start, **options):
    events = observe(outputs, **options)
    if not events or events[0][0] >= start:
        raise ValueError("missing initial stroke")
    if len(events) == 1:
        return "cancel" if events[0][1] == "cancel" else "joined"
    if len(events) != 2 or events[0][1] != "lift" or events[1] != (start, "lift"):
        raise ValueError(f"unexpected contacts for tap at {start}: {events}")
    return "separate"


RISE = Rule("rise-90", check=True, rise=90)
RULES = (Rule("Motion"), RISE)
LOG = EXAMPLES / "swipe-delivery-a4lite.log.gz"


def recorded(log=print):
    """Keep cue labels separate from measured strength and release timing."""
    glides, taps = [], []
    for i, (cue, before, motion, frames) in enumerate(swipe_holdout.windows(LOG, "retry-delivery"), 1):
        rows = [f.samples for f in frames]
        runs = list(swipe_holdout.runs(before))
        buffered = RISE.replay(rows, before)
        if cue == swipe_grid.GLIDE:
            stroke, = runs
            glides.append((rows, stroke.last))
            log(i, "glide", "last peak", frames[stroke.last].screen_peak,
                  "extra scans", swipe_holdout.compare(before, buffered)[-1])
        else:
            stroke, tap = runs
            taps.append(rows[tap.first:tap.last + 1])
            log(i, "retap", "gap", tap.first - stroke.last - 1, "first peak", frames[tap.first].screen_peak)
        expected = [(r.first, "lift") for r in runs]
        for stream in (before, motion, buffered):
            for skip in (0, 1):
                if observe(stream, skip) != expected:
                    raise ValueError(f"changed recorded contact in window {i}")
    return glides, taps


def lite_inputs(glides, taps):
    """Move a measured tap earlier in time. Replace whole rows, keeping sensor positions."""
    for (stroke, last), tap, gap in product(glides, taps, range(1, 8)):
        start = last + 1 + gap
        yield gap, stroke[:start] + tap + [grid()] * 2, start


def score(cases):
    counts = Counter()
    for gap, rows, start in cases:
        before = list(predictions(rows, model=Confirmed()))
        original = list(swipe_holdout.runs(before))
        if (len(original) < 2 or original[-2].last != start - gap - 1 or original[-1].first != start
                or original[-1].last != len(rows) - 3):
            raise ValueError("expected a separate tap followed by two clear scans")
        for rule in RULES:
            outputs = rule.replay(rows, before)
            if outputs[start].report != before[start].report or not outputs[start].pulse:
                raise ValueError("lost tap onset")
            for mode, skip, alternate in (("first", 0, False), ("second", 1, False), ("alternate", 1, True)):
                outcome = boundary(outputs, start, skip=skip, alternate=alternate)
                counts[rule.name, mode, gap, outcome] += 1
    return counts


def main():
    for name, n, scans, us in timeout_controls():
        print(name, n, "timeouts, max scan delta", scans, "max read interval (us)", us)
    glides, taps = recorded()
    marked = ((gap, rows, start) for _, gap, _, rows, start, _ in swipe_holdout.tap_inputs())
    for device, cases in (("Lite", lite_inputs(glides, taps)), ("A4", marked)):
        counts = score(cases)
        print(device, "rule delivery separate joined cancel | failures by original gap (1..7)")
        for rule, mode in product(RULES, ("first", "second", "alternate")):
            totals = Counter()
            failures = []
            for gap in range(1, 8):
                row = {result: counts[rule.name, mode, gap, result] for result in ("separate", "joined", "cancel")}
                totals.update(row)
                failures.append(row["joined"] + row["cancel"])
            print(rule.name, mode, totals["separate"], totals["joined"], totals["cancel"], "|", *failures)


if __name__ == "__main__":
    main()
