"""Experiment 149. Wait for the drop to persist before strengthening lift correction."""

import argparse
from collections import Counter
from functools import partial
from itertools import groupby

from lab import history_controls, margin_sweep, recorded_noise, retap_deficit
from lab.centered_retaps import interval
from lab.guard_paths import full_grids
from lab.coordinates import NOISE, THRESHOLD
from lab.recovery import CLOSED


DELAYS = {"Wait8": 3, "Wait16": 11}
RULES = ("Current", 18, *DELAYS)


class Deferred(retap_deficit.Correction):
    """Publish Current until a parallel 18-count proposal survives the wait."""

    def __init__(self, extra):
        super().__init__("Current")
        self.probe = retap_deficit.Correction(18)
        self.extra = extra
        self.promoted = None

    def report(self, scan, samples):
        result = super().report(scan, samples)
        probe = self.probe
        if probe is None:
            return result

        # Only the proposal needs another history. It never tracks contacts
        # or sees the untouched calibration used to score the experiment.
        probe.paused = self.paused
        probe.step(scan, samples)
        if probe.state == CLOSED or scan > self.last_scan or (probe.state and not probe.paused):
            self.probe = None
        elif probe.state and scan > probe.state:
            # Compare against the least negative sample that set each shift.
            # Keep the normal one-scan join opportunity for late electrodes.
            changed = any(abs(value + shift + probe.margin) > NOISE
                          for value, shift in zip(samples, probe.shift, strict=True) if shift)
            if changed or max(samples) >= THRESHOLD or result.screen or result.home or probe.overflow:
                self.probe = None
            elif scan == probe.state + self.extra:
                # Current scan used the old shifts. Close any outstanding
                # search so the new list cannot be overwritten later.
                self.shift = probe.shift.copy()
                self.state = probe.state
                self.promoted = scan + 1
                self.probe = None
        return result


def correction(rule):
    if rule in DELAYS:
        return Deferred(DELAYS[rule])
    return retap_deficit.Correction(rule)


replay = partial(retap_deficit.replay, factory=correction)


def columns(rows):
    return {rule: replay(rows, rule)[2] for rule in RULES}


def controls(*, rules=RULES, run=replay, compare=columns):
    for device in ("a4", "a4lite"):
        for trial in retap_deficit.matched(device, rules=rules, run=run):
            print(device, *trial)
    totals, missed = retap_deficit.transfers(recorded_noise.cases(), rules=rules, run=run)
    for key, runs in missed.items():
        print("Miss", *key, *(run.hits for run in runs.values()))
    for key, counts in totals.items():
        print(*key, dict(counts))
    for rule, score, pairs in margin_sweep.disturbed(model_columns=compare, rules=rules):
        print("Disturbed", rule, score, "pairs", pairs)
    for rule, counts in history_controls.fades(model=compare, rules=rules).items():
        print("Fades", rule, dict(counts))


def quick_inputs():
    """Shorten only the quiet gap, retaining two approach and 24 release scans."""
    for exp, n, _, frames in full_grids():
        span = interval(frames)
        if span is None:
            continue
        gap, begin, end = span
        lift = begin - gap
        probe = correction(18)
        for f in frames[:begin]:
            probe.report(f.scan, f.samples)
        if not probe.paused:
            continue
        first = probe.state + 1 - frames[0].scan
        if not lift < first < begin - 18:
            raise ValueError("missing or late proposal")
        rows = [f.samples for f in frames]
        # Align to the original alternating bank. Group delays in pairs
        # so that every recording contributes exactly once per group.
        for delay in range((begin - first) % 2, 16, 2):
            i = first + delay
            data = rows[:i] + rows[begin - 2:end + 24]
            yield (exp, n, delay), data, lift, i + 2, i + 2 + end - begin


def quick(inputs, *, rules=RULES, run=replay):
    totals = {}
    for (exp, n, delay), rows, lift, begin, end in inputs:
        for rule in rules:
            model, _, outputs = run(rows, rule)
            down = [bool(o.report[0]) for o in outputs]
            for i in range(lift, len(rows)):
                points, home, cancel = outputs[i].report
                if home or cancel or len(points) > 1 or outputs[i].pulse != (down[i] or down[i - 1]):
                    raise ValueError(f"unexpected contact or pulse in {exp}/{n}")
            hits = sum(down[begin:end])
            if rule == "Current":
                original = hits
            counts = totals.setdefault((delay // 2 * 2, rule), Counter())
            counts["trials"] += 1
            counts["seen"] += bool(hits)
            counts["scans"] += hits
            counts["dropped"] += bool(original) and not hits
            counts["lost"] += max(0, original - hits)
            counts["early"] += sum(down[lift:begin])
            counts["late"] += sum(down[end:])
            counts["split"] += sum(active for active, _ in groupby(down[begin:end])) > 1
            if rule in DELAYS:
                counts["ready"] += model.promoted is not None and model.promoted <= 17 + begin
    return totals


def drops():
    """Sweep the same depths and neighboring drops as 148 through both deadlines."""
    for neighbor in (116, 180):
        for length in (4, 5, 7, 8, 9, 15, 16, 17, 32):
            for rule in RULES:
                failures = []
                for depth in range(THRESHOLD, THRESHOLD + NOISE + 1):
                    hits = margin_sweep.negative(rule, depth, neighbor, length=length, run=replay)
                    if hits not in (0, 12):
                        raise ValueError("partial report after a drop")
                    if hits:
                        failures.append(depth)
                yield neighbor, length, rule, failures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--controls", action="store_true", help="replay transfers, disturbances and slow lifts")
    mode.add_argument("--lifts", action="store_true", help="replay partial lifts and check surviving IDs")
    args = parser.parse_args()
    if args.controls:
        controls()
    elif args.lifts:
        margin_sweep.lifted_pairs(model_columns=columns, rules=RULES)
    else:
        for neighbor, length, rule, failures in drops():
            print("Drop", neighbor, length, rule, "persistent", len(failures), "first", min(failures, default=None))
        for key, counts in quick(quick_inputs()).items():
            print("Quick", *key, dict(counts))
