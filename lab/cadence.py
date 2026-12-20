"""Compare saved OEM counter, GPIO9 and independent reset timings without a reader."""

import gzip
from itertools import pairwise
from statistics import median

from lab import irq, starts
from lab.paths import EXAMPLES


def rate(rows):
    """Use the counter before each read. Time is the host observation, in seconds."""
    first = previous = None
    for line in rows:
        t, source, _, before, *_ = line.split()
        current = float(t), int(before, 16)
        if source != "F" or (previous and any(a >= b for a, b in zip(previous, current))):
            raise ValueError("expected increasing OEM times and counters")
        first = first or current
        previous = current
    if first == previous:
        raise ValueError("need two or more readings")
    return (previous[1] - first[1]) / (previous[0] - first[0])


def pulses(samples):
    rises = [t for sample in samples for t, level in sample.edges if level]
    gaps = [b - a for a, b in pairwise(rises) if b - a < 50000]
    return len(gaps), median(gaps)


def resets(path):
    """Check the whole recording before using its 30 short, clear resets."""
    starts.replay(path)
    with gzip.open(path, "rt") as log:
        next(log)
        for _ in starts.IDLE[:-1]:
            _, reset, prepared, uploaded = next(log).split()
            ends = [int(next(log).split()[1]) for _ in range(starts.SHORT)]
            next(log)  # END
            yield (ends[0] - int(reset), int(uploaded) - int(prepared),
                   (ends[-1] - ends[0]) / (len(ends) - 1))


def main():
    for name in ("sweeps", "bezel", "paired"):
        with gzip.open(EXAMPLES / f"{name}.log.gz", "rt") as log:
            hz = rate(log)
        print(f"{name}: {hz:.2f} B4 increments/s, {1000 / hz:.3f} ms/increment")
    for name in ("first", "last"):
        lines = (EXAMPLES / f"live-{name}.txt").read_text().splitlines()
        frames = [int(line.split()[1], 16) for line in lines]
        print(f"dispatch {name}: {frames[0]}..{frames[-1]}, steps {sorted({b - a for a, b in pairwise(frames)})}")
    for variant in ("basic", "mask", "start", "seq0", "seq7", "seq14", "seq15", "seq16"):
        rows = (EXAMPLES / f"independent-{variant}.txt").read_text().splitlines()
        # First capture follows warm-up. Later waits include the cost of
        # collecting the preceding pair of word maps. Compare like with like.
        waits = [65536 - int(line.split()[2], 16) for line in rows]
        print(f"{variant}: first {waits[0]}, median following {median(waits[1:]):g} polls consumed")
    for name in ("oem", "touch"):
        _, samples = irq.load(EXAMPLES / f"irq-{name}.log.gz")
        count, period = pulses(samples)
        print(f"{name}: {count} GPIO9 gaps under 50 ms, median {period / 1000:.3f} ms")
    for name in ("a4", "a4lite"):
        trials = list(resets(EXAMPLES / f"starts-idle-{name}.log.gz"))
        ready, upload, interval = map(median, zip(*trials))
        print(f"{name}: reset {ready/1000:.2f} ms, upload {upload/1000:.2f} ms, scan {interval/1000:.3f} ms")
        print("samples/bank   projected ms at 100 kHz   with upload time quartered")
        for n in (32, 16, 13, 8, 4):
            # Assume unchanged setup and scan period. Scaling only the upload
            # ignores bus overhead, retries and any change in host software.
            estimate = ready - (64 - 2 * n) * interval
            print(f"{n:12} {estimate/1000:25.1f} {(estimate - .75 * upload)/1000:28.1f}")


if __name__ == "__main__":
    main()
