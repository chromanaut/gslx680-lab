"""Experiment 152. Compare constructed negative drops with full-rate A4 recordings."""

from collections import deque
from typing import NamedTuple

from lab.baseline import starts
from lab.centered_retaps import reference_values
from lab.coordinates import NOISE, THRESHOLD
from lab.onset_baseline import burst
from lab.peaks import NEIGHBORS
from lab.retap_deficit import replay


# Full-screen, signed, consecutive scans with the same 16-scan calibration.
IDLE = ("grid-onsets-idle", "grid-idle", "distant-idle", "distant-lifts-idle",
        "distant-movement-idle", "secondary-idle", "close-idle", "gentle-idle", "slow-idle")
HELD = ("grid-onsets", "grid-lifts", "distant-lifts", "distant-movement", "secondary-pairs",
        "close-pairs", "gentle-center", "gentle-control", "slow-singles", "slow-pairs")


def recordings(device):
    """The first 32 reference scans precede placement cues, even on held trials."""
    sources = {"a4": (("grid-onsets-idle",), ("grid-onsets",)), "a4lite": (IDLE, HELD)}
    for kind, names in zip(("idle", "held"), sources[device], strict=True):
        for name in names:
            runs = iter(starts(f"{name}-{device}"))
            for n, ((_, reference), (start, frames)) in enumerate(zip(runs, runs, strict=True), 1):
                if (start.channels != tuple(range(141)) or len(frames) != 1025
                        or len(reference) < 32 or reference[0].scan != 17 or frames[0].scan != 17):
                    raise ValueError("expected paired full-grid captures")
                yield "reference", name, n, reference[:32], None
                yield kind, name, n, frames, start


class Profile(NamedTuple):
    depth: int
    sustained: int
    duration: int
    width: int


def profile(rows, clear):
    """Independent maxima over quiet intervals. Durations follow one electrode."""
    history = deque(maxlen=5)
    streak = [0] * 140
    depth = sustained = duration = width = 0
    for row, quiet in zip(rows, clear, strict=True):
        if not quiet:
            history.clear()
            streak = [0] * 140
            continue
        screen = row[:140]
        depth = max(depth, -min(screen))
        streak = [n + 1 if v <= -THRESHOLD else 0 for n, v in zip(streak, screen, strict=True)]
        duration = max(duration, max(streak))
        history.append(screen)
        if len(history) == 5:
            # Keep the shallowest depth on each cell. Ignore the range
            # limit here to give idle noise the benefit of the doubt.
            floors = [-max(values) for values in zip(*history)]
            sustained = max(sustained, max(floors))
            for c, value in enumerate(floors):
                if value >= THRESHOLD:
                    width = max(width, 1 + sum(floors[j] >= NOISE for j in NEIGHBORS[c]))
    return Profile(depth, sustained, duration, width)


class Result(NamedTuple):
    paused: bool
    corrected: bool
    quiet: int
    peak: int | None
    crossings: int
    reports: int


def check(rows, clear, rule, *, interrupt=False):
    """Replay every report, including scan 1041, just past the correction deadline."""
    if interrupt:
        rows = [(*rows[0][:140], 300), *rows[1:]]
    model, _, outputs = replay(rows, rule)
    quiet = crossings = reports = 0
    peak = None
    for i, (row, eligible, shift, out) in enumerate(zip(rows, clear, model.shifts, outputs, strict=True)):
        if not eligible or (interrupt and i == 0):
            continue
        reports += bool(out.report[0] or out.report[1] or out.report[2])
        if any(shift):
            quiet += 1
            high = max(v + s for v, s in zip(row, shift, strict=True) if s)
            peak = high if peak is None else max(peak, high)
            crossings += high >= THRESHOLD
    return Result(model.paused, any(model.shift), quiet, peak, crossings, reports)


def run(device):
    profiles, results = {}, {}
    for kind, name, n, frames, start in recordings(device):
        rows = [f.samples for f in frames]
        clear = [max(f.peak, f.bezel) < THRESHOLD for f in frames]
        if kind != "held" and not all(clear):
            raise ValueError("reference activity in an idle window")
        # Only scans 17 through 1040 can initiate a correction.
        stats = profile(rows[:1024], clear[:1024])
        profiles.setdefault(kind, []).append(stats)
        if kind == "held":
            # Same scans with the separate untouched calibration for each bank.
            # No injected pulse and no knowledge of the reference in the detector.
            rebased = [tuple(reference_values(start, f)) for f in frames]
            control = profile(rebased[:1024], clear[:1024])
            profiles.setdefault("rebased", []).append(control)
            results.setdefault(("rebased", False, 18), []).append(check(rebased, clear, 18))
        for interrupt in ((False,) if kind == "held" else (False, True)):
            for rule in ("Current", 18):
                result = check(rows, clear, rule, interrupt=interrupt)
                key = kind, interrupt, rule
                results.setdefault(key, []).append(result)
                if kind == "held" and rule == 18:
                    print(device, name, n, stats, result, "rebased sustained", control.sustained)
    for kind, data in profiles.items():
        print(device, kind, len(data), *(f"{field}={min(v)}..{max(v)}"
              for field, v in zip(Profile._fields, zip(*data), strict=True)))
    for key, data in results.items():
        peaks = [r.peak for r in data if r.peak is not None]
        print(device, *key, "starts", len(data), "paused", sum(r.paused for r in data),
              "corrected", sum(r.corrected for r in data), "quiet shifted", sum(r.quiet for r in data),
              "peak", max(peaks, default=None), "crossings", sum(r.crossings for r in data),
              "reports", sum(r.reports for r in data))


if __name__ == "__main__":
    for neighbor in (144, 220):
        rows = burst([(0,) * 141] * 21, 1, neighbor=neighbor)
        clear = [False] + [True] * 20
        print("Constructed", neighbor, profile(rows, clear), check(rows, clear, 18))
    for device in ("a4", "a4lite"):
        run(device)
