"""Experiment 159. Retry a quiet reference after a one-scan contact."""

import argparse
from collections import Counter

from lab import reference_age, reference_window, slow_lifts
from lab.baseline import starts
from lab.live_pairs import RETURN
from lab.onset_baseline import burst
from lab.retap_deficit import Correction


RULES = ("Once", "Retry", "Confirm")


class Retry(reference_window.Window):
    """Allow one more admission from the same window if the first lasts one scan."""

    def __init__(self, skip, *, method="median", width=10):
        super().__init__(method, width, skip)
        self.admitted = False
        self.used = False

    def reference(self):
        self.used = False
        return super().reference()

    def take(self):
        self.admitted = True
        if self.used:
            return super().take()
        # Leave the backup in place with its original age. If support
        # continues next scan, Wait passes against this same anchor and
        # clears the backup. Otherwise it can win just once more.
        self.used = True
        return self.older


def proposals(rows, history, confirm):
    scans = slow_lifts.proposals(rows, "Wait", history=history, model=Correction(18))
    for reading, points, mixed in scans:
        if confirm and history.admitted:
            # Keep the detector active, but defer publication until another
            # scan passes. No provisional ID, interrupt or release is emitted.
            points = []
        history.admitted = False
        yield reading, points, mixed


def replay(rows, skip, rule):
    if rule not in RULES:
        raise ValueError("unknown retry rule")
    if rule == "Once":
        return reference_window.replay(rows, "median", 10, skip)
    history = Retry(skip)
    return list(slow_lifts.track(proposals(rows, history, rule == "Confirm")))


def spans(frames, outputs):
    """Return inclusive contact intervals after the cue, using actual scan numbers."""
    runs = []
    for f, out in zip(frames[RETURN:], outputs[RETURN:], strict=True):
        if out.report[0]:
            if runs and f.scan == runs[-1][1] + 1:
                runs[-1] = (runs[-1][0], f.scan)
            else:
                runs.append((f.scan, f.scan))
    return runs


def controls(device):
    """Check every output against the corresponding one-use median."""
    totals = Counter()
    for kind, name, n, frames in reference_age.captures(device):
        rows = [f.samples for f in frames]
        totals[kind] += 1
        for skip in (2, 4, 6):
            once = replay(rows, skip, "Once")
            reference_age.audit(frames, once)
            for rule in ("Retry", "Confirm"):
                outputs = replay(rows, skip, rule)
                counts = reference_age.audit(frames, outputs)
                if kind == "idle" and (counts["active"] or counts["clear"]):
                    raise ValueError(f"unexpected idle point on {name} start {n}")
                if outputs != once:
                    changes = [f.scan for f, a, b in zip(frames, once, outputs, strict=True) if a != b]
                    print(device, name, n, skip, rule, "changed", len(changes), changes[0], changes[-1],
                          "contacts", spans(frames, once), "->", spans(frames, outputs),
                          reference_window.coverage(frames, outputs))
    print(device, "starts", totals)


def short_tap(frames, length, *, ordinary=False):
    """Truncate the A4 return at scan 575 and substitute quiet rows for the tail."""
    samples = {f.scan: f.samples for f in frames}
    rows = [f.samples for f in frames if f.scan < 575 + length]
    if ordinary:
        for i in range(len(rows) - length, len(rows)):
            row = list(rows[i])
            row[67] = 300
            rows[i] = tuple(row)
    rows.extend(samples[scan] for scan in range(547, 551))
    return rows


def false_holds(skip, rule):
    for neighbor in (144, 220):
        rows = burst([(0,) * 141] * 21, 1, neighbor=neighbor)
        yield sum(bool(out.report[0]) for out in replay(rows, skip, rule)[9:])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--controls", action="store_true", help="compare all idle and held starts")
    if parser.parse_args().controls:
        for device in ("a4", "a4lite"):
            controls(device)
        return
    gentle, normal, clear = [f for _, f in list(starts("margin-lifts-a4"))[1::2]]
    lite = list(starts("gentle-center-a4lite"))[7][1]
    for name, trial in (("A4", gentle), ("Lite", lite), ("Normal", normal), ("Hands off", clear)):
        rows = [f.samples for f in trial]
        print(name, "active reference scans", sum(f.down for f in trial[RETURN:]))
        for skip in (2, 4, 6):
            for rule in RULES:
                out = replay(rows, skip, rule)
                print(skip, rule, spans(trial, out), reference_window.coverage(trial, out))
    for rule in RULES:
        for ordinary in (False, True):
            for length in (1, 2, 3):
                rows = short_tap(gentle, length, ordinary=ordinary)
                out = replay(rows, 4, rule)
                tail = out[-length - 4:]
                print(rule, "raw" if ordinary else "fallback", length,
                      "points", [len(o.report[0]) for o in tail], "pulses", [int(o.pulse) for o in tail])
        for skip in (2, 4, 6):
            print(skip, rule, "false hold lengths", *false_holds(skip, rule))


if __name__ == "__main__":
    main()
