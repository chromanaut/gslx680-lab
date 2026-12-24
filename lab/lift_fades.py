"""Experiment 141. Make a slower release from measured held and clear samples."""

from typing import NamedTuple

from lab import live_pairs, slow_approach
from lab.bank_replay import rebase
from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD
from lab.slow_lifts import tracked


class Fade(NamedTuple):
    source: str
    round: int
    startup: int   # 0 keeps the original startup, 1–4 use experiment 136
    length: int
    rows: list
    reference: list


def ramp(held, clear, length):
    """Pair real scans from the same bank. Finish at the measured clear level."""
    for i in range(length):
        yield [a + round((b - a) * (i + 1) / length)
               for a, b in zip(held[i], clear[i], strict=True)]


def cases():
    donors = list(starts("close-pairs-a4lite"))[1::2]
    for name in ("gentle-center-a4lite", "gentle-control-a4lite"):
        runs = list(starts(name))[1::2]
        for n, (src, frames) in enumerate(runs, 1):
            end = max(i for i, frame in enumerate(frames) if frame.down) + 1
            first = end - 32
            if not all(f.down for f in frames[first:end]) or end + 32 > len(frames):
                raise ValueError("expected 32 held and 32 clear scans")
            values = [reference_values(src, f) for f in frames]
            held, clear = values[first:end], values[end:end + 32]
            for length in (8, 32):
                tail = list(ramp(held, clear, length)) + clear[:16]
                reference = values[live_pairs.RETURN:first] + tail
                for k, (dst, prefix) in enumerate([(src, frames), *donors]):
                    if (dst.index - src.index) % 2:
                        raise ValueError("mismatched scan banks")
                    rows = [f.samples for f in prefix[:live_pairs.RETURN]]
                    rows.extend(rebase(row, dst, src.index + 17 + i)
                                for i, row in enumerate(reference, live_pairs.RETURN))
                    if k == 0 and rows[:first] != [f.samples for f in frames[:first]]:
                        raise ValueError("original prefix changed")
                    yield Fade(name, n, k, length, rows, reference)


def evaluate(case):
    """Compare the last reported scan to the last reference peak at or above 180."""
    last = max(i for i, row in enumerate(case.reference, live_pairs.RETURN)
               if max(row[:140]) >= THRESHOLD)
    result = {}
    for rule in slow_approach.RULES:
        reports = list(tracked(case.rows, rule))
        final = None
        bridges = []
        for i in range(live_pairs.RETURN, len(reports)):
            out = reports[i]
            points, home, cancel = out.report
            if home or cancel or len(points) > 1:
                raise ValueError("unexpected additional contact or cancellation")
            if points:
                final = i
            if out.bridged:
                bridges.append(i - last)
        if final is not None:
            tail = reports[final + 1:]
            if len(tail) < 2 or not tail[0].pulse or any(p.pulse for p in tail[1:]):
                raise ValueError("incorrect final release pulse")
        result[rule] = (None if final is None else final - last, tuple(bridges))
    return result


def main():
    print("Source, round, startup, fade length, last scan minus reference and bridge offsets")
    for case in cases():
        print(*case[:4], evaluate(case))


if __name__ == "__main__":
    main()
