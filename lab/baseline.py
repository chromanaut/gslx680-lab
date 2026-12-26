"""Rebaseline consecutive post-start scans. This cannot model analog settling."""

import gzip

from lab import held
from lab.coordinates import NOISE, THRESHOLD
from lab.paths import EXAMPLES
from lab.recovery import Recovery


def bank_mean(rows):
    n = len(rows)
    return tuple((sum(column) + n // 2) // n for column in zip(*rows, strict=True))


def paired_mean(rows):
    """Pair scans eight apart in the same bank. Reject isolated high readings."""
    if len(rows) != 8:
        raise ValueError("paired calibration needs eight samples per bank")

    def mean(values):
        pairs = zip(values[:4], values[4:])
        total = sum(a + b if abs(a - b) <= NOISE else 2 * min(a, b) for a, b in pairs)
        return (total + 4) // 8

    return tuple(mean(column) for column in zip(*rows, strict=True))


def second_lowest(rows):
    """Ignore one downward outlier, allowing up to six high samples per bank."""
    if len(rows) != 8:
        raise ValueError("second-lowest calibration needs eight samples per bank")
    return tuple(sorted(column)[1] for column in zip(*rows, strict=True))


def subtract(row, bias):
    return tuple(x - y for x, y in zip(row, bias, strict=True))


def replay(rows, samples, *, refine=False, estimate=bank_mean):
    """Yield residuals after a virtual reset. Row zero can be from either bank."""
    if estimate is not bank_mean and (samples != 8 or refine):
        raise ValueError("this estimator requires a fixed eight samples per bank")
    if samples == 0:  # Control with the original 32-sample means from startup.
        yield from rows
        return
    if samples < 1 or len(rows) <= 2 * samples:
        raise ValueError("need a full baseline and at least one later scan")
    # The log has signed deltas. Each bank's old integer mean cancels
    # when we subtract a fresh estimate from that same bank.
    banks = [rows[i:2 * samples:2] for i in range(2)]
    seed = list(map(estimate, banks))
    bias = seed.copy()
    for i in range(2 * samples, len(rows)):
        bank = i % 2
        row = rows[i]
        yield subtract(row, bias[bank])
        # Optional finite refinement. Gate on BOTH signs against the original
        # seed. Freeze both banks on the first excursion. Never restart.
        if refine and i < 64:
            if max(map(abs, subtract(row, seed[bank]))) > NOISE:
                refine = False
            else:
                banks[bank].append(row)
                bias[bank] = bank_mean(banks[bank])


def runs(name):
    for _, frames in starts(name):
        yield frames


def starts(name):
    """Yield the startup calibration alongside each verified scan sequence."""
    yield from starts_from_log(EXAMPLES / f"{name}.log.gz")


def starts_from_log(path, *, expected=None):
    held.replay(path, cue=lambda _: None)
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        mode = next(log).strip()
        if expected is not None and mode != expected:
            raise ValueError(f"expected a {expected} recording")
        tag = held.MODES[mode]
        reference = None
        frames = []
        for line in log:
            if line.startswith(")"):
                frames.append(start.frame(line.strip()))
                continue
            if frames:
                yield start, frames
                frames = []
            if line.strip() == "end":
                break
            if tag == "q" and line.startswith("R "):
                continue  # Already checked the observer readback in held.replay.
            if tag in ("g", "d", "x", "z", "j"):
                start = held.Start(line.strip(), reference, tag=tag)
                reference = start.means if reference is None else None
            elif tag in ("t", "u", "v", "w", "y", "q", "k"):
                start = held.Start(line.strip(), tag=tag)
            elif mode.startswith("follow-"):
                if line.startswith("r "):
                    first = int(line.split()[1])
                    reference = held.selected_start(line.strip(), "r", first).means
                    start = held.selected_start(next(log).strip(), "f", first, reference)
                else:
                    start = held.Start(line.strip(), tag=tag)
            else:
                start = held.Start(line.strip(), reference, tag=tag)
                if reference is None:
                    reference = start.means


def idle_trials(name):
    # Use only the thirty equal-length trials, skipping the extended reference.
    _, *trials = runs(name)
    return [[frame.samples for frame in frames] for frames in trials]


def retaps():
    """Reconstruct the quick and delayed retap intervals used by experiment 32."""
    for name in ("recovery", "six", "join", "five"):
        _, *trials = runs(name + "-window")
        for trial, frames in enumerate(trials):
            # The next held start may be cued before this log segment ends.
            lift = next(i for i, f in enumerate(frames) if not f.down)
            tap = next(i for i in range(lift + 1, len(frames)) if frames[i].down)
            end = next(i for i in range(tap, len(frames)) if not frames[i].down)
            if end + 24 > len(frames) or any(f.down for f in frames[end:end + 24]):
                raise ValueError("missing 24 clear scans after the retap")
            yield (trial < 6, f"{name}-window trial {trial + 1}",
                   [f.samples for f in frames[:end + 24]], lift, tap, end)


def score(rows, lift, tap, end, n, refine, *, estimate=bank_mean):
    """Count only a contiguous response during the return touch, none outside."""
    if lift < 2 * n:
        return None
    recovery = Recovery(20, stable=5, window=1024, join=True)
    # Recovery counts the 1,024 scans after its own scan 64.
    active = [i for i, delta in enumerate(replay(rows, n, refine=refine, estimate=estimate), 2 * n)
              if recovery.step(65 + i - 2 * n, delta) >= THRESHOLD]
    return bool(active and tap <= active[0] and active[-1] < end
                and len(active) == active[-1] - active[0] + 1)


def overlaps(trials, n, refine, *, estimate=bank_mean):
    """Compare simultaneous activity against each region's untouched reference."""
    missed = []
    for name, index, frames in trials:
        rule = Recovery(21, stable=5, window=1024, join=True, bezel=20)
        rows = [f.samples for f in frames]
        lift = next(i for i, f in enumerate(frames) if not f.down and f.bezel < THRESHOLD)
        for i, delta in enumerate(replay(rows, n, refine=refine, estimate=estimate), 2 * n):
            # Corrections made on this scan apply starting with the next one.
            values = [d + s for d, s in zip(delta, rule.shift, strict=True)]
            rule.step(65 + i - 2 * n, delta)
            f = frames[i]
            expected = (f.down, f.bezel >= THRESHOLD) if i >= lift else (False, False)
            actual = max(values[:20]) >= THRESHOLD, values[20] >= THRESHOLD
            if actual != expected:
                missed.append((name, index, f.scan, actual, expected))
    return missed


def main():
    readers = [idle_trials(name) for name in ("combined-idle", "lite-combined-idle")]
    cases = list(retaps())
    paired = [(name, index, frames)
              for name in ("combined-touch", "lite-combined-touch", "lite-combined-center")
              for index, frames in enumerate(list(runs(name))[1:], 1)]
    print("Idle: max absolute residual on rows 6/7 and Home (A4, Lite)")
    print("Retap: clean/eligible projections; exclude lifts inside the seed")
    print("Original uses recorded means. Others estimate them again after startup.")
    print("Region mismatches give log, reset, scan, predicted and reference (screen, Home).")
    for n, refine in ((0, False), (32, False), (16, False), (13, False), (8, False), (4, False), (8, True)):
        peaks = [max(abs(x) for rows in trials for r in replay(rows, n, refine=refine) for x in r)
                 for trials in readers]
        results = []
        for quick in (True, False):
            outcomes = {label: score(*case, n, refine) for fast, label, *case in cases if fast == quick}
            values = list(outcomes.values())
            results.append(f"{values.count(True)}/{len(values) - values.count(None)}")
            failed = [label for label, ok in outcomes.items() if ok is False]
            if failed:
                results[-1] += f" missed {failed}"
        misses = overlaps(paired, n, refine)
        label = "original" if not n else f"{n:2} {'refine' if refine else 'fixed'}"
        print(f"{label:9} idle {peaks}  quick {results[0]} delayed {results[1]}  region mismatches {misses}")


if __name__ == "__main__":
    main()
