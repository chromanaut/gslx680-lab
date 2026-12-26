"""Experiment 167. Compare live confirmed retry with Wait on identical scans."""

import argparse
from pathlib import Path

from lab import approach_wait, live_pairs, reference_age, slow_lifts
from lab.baseline import starts_from_log
from lab.confirmed_retry import Confirmed
from lab.coordinates import THRESHOLD
from lab.paths import EXAMPLES
from lab.retap_neighbor_rise import independent_rise
from lab.snapshot_support import Decision, spans


def rejected(frames):
    """Show corrected peak and independent neighbor rise on missed screen scans."""
    model = Confirmed()
    for i, frame in enumerate(frames):
        row = frame.samples
        anchor, shifts = model.reference.anchor, model.shift
        result = model.report(frame.scan, row)
        if i < live_pairs.RETURN or not frame.down or result.screen:
            continue
        raw = dict(enumerate(row[:140]))
        peak = max(v + shifts[k] for k, v in raw.items())
        witness = None
        if peak >= THRESHOLD:
            witness = independent_rise(raw, dict(enumerate(shifts)), anchor)
        yield frame.scan, peak, witness


def score(start, frames):
    """Compare the verified controller reports with the same input under Wait."""
    current = live_pairs.verify(frames, tag="j")
    before = list(approach_wait.predictions([f.samples for f in frames]))
    if not start.rule.paused or not any(
            slow_lifts.region(point) == "bottom"
            for output in current[:live_pairs.RETURN] for _, point in output.report[0]):
        raise ValueError("missing bottom interruption")
    trace = [Decision(f.retry & 15) for f in frames]
    changed = [f.scan for f, a, b in zip(frames, before, current, strict=True)
               if (a.report, a.pulse) != (b.report, b.pulse)]
    results = {}
    for name, outputs in (("Wait", before), ("Live", current)):
        reference_age.audit(frames, outputs)
        if outputs[live_pairs.RETURN - 1].pulse:
            raise ValueError(f"{name} still active at the return cue")
        # Neither probe bridges a subthreshold scan.
        reports = [slow_lifts.Output(o.report, o.pulse, False) for o in outputs]
        results[name] = slow_lifts.score(start, frames, reports)
    return list(spans(trace)), changed, results


def trials(path):
    runs = list(starts_from_log(path, expected="retry-lifts"))
    for label, (start, frames) in zip(live_pairs.LIFT_ROUNDS["retry-lifts"], runs[1::2], strict=True):
        yield label, frames, *score(start, frames)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path, nargs="?", default=EXAMPLES / "retry-lifts-a4lite.log.gz")
    for label, frames, trace, changed, results in trials(parser.parse_args().log):
        print(label, [(d.name, a, b) for d, a, b in trace], len(changed), "changed scans")
        missed = list(rejected(frames))
        print("  No point while above reference threshold:", len(missed),
              "scans, including", sum(p < THRESHOLD for _, p, _ in missed), "below corrected threshold")
        if missed:
            print("  First misses (scan, corrected peak, unshifted neighbor rise)", missed[:7])
        for name, c in results.items():
            print(f"  {name} center {c['center'] - c['center_miss']}/{c['center']} in {c['center_runs']} runs, "
                  f"bottom {c['bottom'] - c['bottom_miss']}/{c['bottom']}, pairs {c['both']}/{c['pairs']}, "
                  f"{c['switch']} switches, {c['extra']} extra points, {c['release']} releases")


if __name__ == "__main__":
    main()
