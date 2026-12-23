"""Experiment 136. Close and wide returns after a center-held startup on the Lite."""

from math import dist
from statistics import median

from lab import bank_replay, live_pairs, mixed_peaks, pair_continuity
from lab.baseline import starts
from lab.coordinates import THRESHOLD
from lab.live_pairs import RETURN
from lab.local_noise import samples
from lab.peaks import local_peaks, screen


def rounds():
    return list(starts("close-pairs-a4lite"))[1::2]


def measure(rows):
    """Median separation and strength of the weaker reference peak on paired scans."""
    gaps, weak = [], []
    for row in rows:
        points = screen(row)[1]
        if len(points) == 2:
            gaps.append(dist(*points))
            weak.append(min(row[c] for c in local_peaks(row)))
    return round(median(gaps)), round(median(weak))


def compare(start, frames):
    reference = [row for _, row in bank_replay.returns(start, frames)]
    data = [f.samples for f in frames]
    predictions = {"Live": live_pairs.verify(frames)}
    for rule in bank_replay.RULES:
        predictions[rule] = pair_continuity.replay(data, rule)
    scores = {rule: bank_replay.score(reference, data, ps) for rule, ps in predictions.items()}
    reports = [p.report[0] for p in predictions["Live"][RETURN:]]
    gaps = []
    for row, points in zip(reference, reports, strict=True):
        expected = screen(row)[1]
        if len(points) == len(expected) == 2:
            gaps.append(dist(points[0][1], points[1][1]) - dist(*expected))
    return measure(reference), round(median(gaps), 1), scores


def transfer(start, frames, indexed):
    """Apply this startup's two offsets to an independent sequence of gestures."""
    data = [f.samples for f in frames[:RETURN]]
    data.extend(bank_replay.rebase(row, start, index) for index, row in indexed)
    return data, pair_continuity.replay(data, "Both")


def crossed(runs):
    """Replay each new return on the center startup from experiment 130."""
    _, original = list(mixed_peaks.held_rounds())[1]
    for start, frames in runs:
        ref = bank_replay.returns(start, frames)
        data, ps = transfer(*original, ref)
        yield bank_replay.score([row for _, row in ref], data, ps)


def earlier(runs):
    """The older log skips scans. Try both possible starting bank alignments."""
    records = samples("local-touch")
    rows = [r[-1] for r in records]
    for n, (start, frames) in enumerate(runs, 1):
        for phase in (0, 1):
            indexed = [(r[1] + phase, r[-1]) for r in records]
            data, ps = transfer(start, frames, indexed)
            counts = bank_replay.score(rows, data, ps)
            # The original gentle center hold precedes the edge and pair gestures.
            gentle = range(RETURN + 93, RETURN + 212)
            reports = sum(bool(ps[i].report[0]) for i in gentle)
            corrected = sum(max(x + y for x, y in zip(data[i][:140], ps[i - 1].shifts[:140],
                                                       strict=True)) >= THRESHOLD for i in gentle)
            yield n, phase, counts, reports, corrected


def main():
    runs = rounds()
    print("Spacing, first lift, median gap, weaker peak, extra gap, pair counts")
    for (spacing, first), (start, frames) in zip(live_pairs.CLOSE_ROUNDS, runs, strict=True):
        (gap, weak), bias, scores = compare(start, frames)
        print(spacing, first, gap, weak, bias, {k: s["pairs"] for k, s in scores.items()})
    print("New pairs on experiment 130 round 2", [s["pairs"] for s in crossed(runs)])
    print("Old close hold", measure(r[-1] for r in samples("local-touch")))
    print("Startup, phase, old pairs, drops, gentle reports, corrected above threshold")
    for n, phase, counts, reports, corrected in earlier(runs):
        print(n, phase, counts["pairs"], counts["drops"], reports, corrected)


if __name__ == "__main__":
    main()
