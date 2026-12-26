"""Experiment 161. Compare confirmed quiet references with two periodic snapshots."""

import argparse
from collections import Counter, deque

from lab import reference_age, reference_retry, reference_window, short_taps, slow_lifts
from lab.baseline import starts
from lab.live_pairs import RETURN
from lab.onset_baseline import burst


class Snapshots(reference_retry.Retry):
    """Use the older of two snapshots. Both must come from one quiet run."""

    def __init__(self, period, phase, lag=0):
        if not 0 <= phase < period or not 0 <= lag <= 7:
            raise ValueError("invalid sampling phase or verification ring offset")
        super().__init__(1, method="mean", width=1)
        self.period = period
        self.phase = phase
        # Simulate reading an existing verification slot, including the
        # current scan. Only the two rows in self.quiet need extra storage.
        self.ring = deque(maxlen=lag + 1)
        self.clear_quiet()

    def clear_quiet(self):
        super().clear_quiet()
        self.ring.clear()
        self.wait = self.phase

    def remember(self, raw):
        self.ring.append(raw)
        if len(self.ring) < self.ring.maxlen:
            return
        if self.wait:
            self.wait -= 1
            if len(self.quiet) == self.quiet.maxlen:
                self.age += 1
        else:
            self.quiet.append(self.ring[0])
            self.wait = self.period - 1
            # The previous copy is exactly one period older. Count from
            # its source scan, including the lag before it was copied.
            self.age = self.period + len(self.ring) - 1


def replay(rows, history):
    return list(slow_lifts.track(reference_retry.proposals(rows, history, True)))


def candidates():
    yield "median", 4, reference_retry.Retry(4)
    yield "single", 10, reference_retry.Retry(9, method="mean", width=1)
    for period, lag in ((9, 0), (3, 6)):
        for phase in range(period):
            yield f"every-{period}", phase, Snapshots(period, phase, lag)


def controls(device):
    totals = Counter()
    for kind, name, n, frames in reference_age.captures(device):
        rows = [f.samples for f in frames]
        totals[kind] += 1
        tap = short_taps.tap_window(name, n) if kind == "held" else None
        totals["tap windows"] += tap is not None
        baseline = None
        for label, phase, history in candidates():
            out = replay(rows, history)
            counts = reference_age.audit(frames, out)
            if baseline is None:
                baseline = out
            if kind == "idle" and (counts["active"] or counts["clear"]):
                raise ValueError("unexpected idle point")
            if tap:
                left, right = tap
                if out[left:right] != baseline[left:right]:
                    raise ValueError(f"changed tap on {device} {name} {n} {label} {phase}")
            if out != baseline:
                changes = [f.scan for f, a, b in zip(frames, baseline, out, strict=True) if a != b]
                print(device, name, n, label, phase, len(changes), changes[0], changes[-1],
                      reference_window.coverage(frames, out))
    print(device, totals)


def stress(frames):
    """Exercise a short return either side of expiry, then both false holds."""
    counts = {}
    for length in (0, 1, 2, 3):
        for delay in range(-2, 8):
            rows, start = short_taps.shifted(frames, max(1, length), delay)
            if not length:
                del rows[start]  # retain the approach, go directly to the clear tail
            for label, phase, history in candidates():
                outputs = replay(rows, history)
                reference_age.audit(frames[:len(rows)], outputs)
                if not length:
                    if any(o.pulse for o in outputs[RETURN:]):
                        raise ValueError(f"reported empty burst at {label} {phase} delay {delay}")
                    continue
                result = short_taps.score(outputs[RETURN:], start - RETURN, start + length - RETURN)
                count = counts.setdefault((label, phase, length), Counter())
                count.update(short_taps.counts(result))
                count["outside"] += result.early + result.late
    for key, count in counts.items():
        print(*key, "detected", 10 - count["miss"], "delayed", count["delayed"],
              "split", count["split"], "outside", count["outside"],
              "shifted release", count["late_release"] + count["early_release"])
    for neighbor in (144, 220):
        rows = burst([(0,) * 141] * 21, 1, neighbor=neighbor)
        lengths = Counter(sum(bool(o.report[0]) for o in replay(rows, history)[9:])
                          for _, _, history in candidates())
        print("False hold", neighbor, lengths)


def sweep(frames):
    """Vary the age of the oldest sample at approach onset with confirmation enabled."""
    rows = [f.samples for f in frames]
    for method, width in (("mean", 1), ("mean", 2), ("median", 3), ("median", 10)):
        for age in range(width, 21):
            history = reference_retry.Retry(age - width, method=method, width=width)
            yield method, width, age, reference_window.coverage(frames, replay(rows, history))


def cost(history):
    """Additional packed bytes, copies per quiet scan and cells read at freeze.

    The current slot and seven preceding grids already exist. Consecutive
    histories spill one outgoing grid on each steady-state quiet scan.
    """
    if isinstance(history, Snapshots):
        return 2 * 280, 1 / history.period, 0
    extra = max(0, history.quiet.maxlen - 7)
    return extra * 280, int(bool(extra)), 140 * history.width if history.width > 1 else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true", help="check idle, held and cued tap windows")
    if parser.parse_args().controls:
        for device in ("a4", "a4lite"):
            controls(device)
        return
    gentle, normal, clear = [f for _, f in list(starts("margin-lifts-a4"))[1::2]]
    lite = list(starts("gentle-center-a4lite"))[7][1]
    print("Extra bytes, copies per quiet scan, reduction inputs at freeze")
    for label, phase, history in candidates():
        if not isinstance(history, Snapshots) or phase == 0:
            print(label, *cost(history))
    for name, trial in (("A4", gentle), ("Lite", lite)):
        print(name, "statistic, width, oldest age, coverage")
        for method, width, age, result in sweep(trial):
            print(method, width, age, result)
    for name, trial in (("A4", gentle), ("Lite", lite), ("Normal", normal), ("Hands off", clear)):
        rows = [f.samples for f in trial]
        for label, phase, history in candidates():
            print(name, label, phase, reference_window.coverage(trial, replay(rows, history)))
    stress(gentle)


if __name__ == "__main__":
    main()
