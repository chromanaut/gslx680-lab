"""Experiment 73. Hide known neighbors in four-row recordings of held starts."""

from dataclasses import replace
from statistics import median
from typing import NamedTuple

from lab.coordinates import THRESHOLD
from lab.idle_rises import gained_onsets
from lab.peaks import NEIGHBORS
from lab.retap_timing import onset, replay
from lab.short_gap import recordings, replay as control, wide_tap


class Band(NamedTuple):
    channels: tuple[int, ...]
    width: int


class Signal(NamedTuple):
    drift: float
    center: float
    partner: float
    extra: float

    def supported(self):
        # Test the rise pattern alone, without requiring proposed shifts.
        return onset("Third", min(self.center, self.partner), [self.extra])


def target(start):
    """Select by initial calibration, before inspecting any later gesture."""
    i = max(range(start.width), key=lambda k: sum(bank[k] for bank in start.offsets))
    c = start.channels[i]
    if len(NEIGHBORS[c]) == 8 and set(NEIGHBORS[c]).issubset(start.channels):
        return c
    return None


def masks(channels, c, rows):
    """Hide the row on either side of c. Optionally discard the distant row too."""
    if rows not in (2, 3):
        raise ValueError("expected two or three rows")
    for side in (-1, 1):
        hidden = c // 10 + side
        keep = tuple(j for j in channels if j // 10 != hidden
                     and (rows == 3 or abs(j // 10 - c // 10) <= 1))
        yield hidden * 10, keep


def signal(channels, c, changes, drift=None):
    if drift is None:
        drift = median(changes[j] for j in channels)
    adjacent = sorted((changes[j] - drift for j in NEIGHBORS[c] if j in channels), reverse=True)
    return Signal(drift, changes[c] - drift, *adjacent[:2])


def visible(start, frames, channels):
    """Limit observation only. Apply the actual initial and follow-up shifts on time."""
    initial, late, _ = start.groups
    decision = start.rule.state
    indices = [(start.channels.index(j), j) for j in channels]
    return tuple(any(f.samples[i] + (initial.get(j, 0) if f.scan > decision else 0)
                     + (late.get(j, 0) if f.scan > decision + 1 else 0) >= THRESHOLD
                     for i, j in indices) for f in frames)


def refit(start, frames, channels):
    """Replay both paths on the reduced inputs. Preserve Home and channel numbers."""
    band = Band(channels + (140,), len(channels))
    indices = [start.channels.index(j) for j in band.channels]
    cropped = [replace(f, samples=tuple(f.samples[i] for i in indices)) for f in frames]
    ordinary = control(band, cropped)
    timed = replay(band, cropped, ordinary)["Sustained"]
    return ordinary, timed


def first(screen, begin, end):
    return next((i - begin for i in range(begin, end) if screen[i]), None)


def compare(name, start, frames, c, rows):
    channels = start.channels[:start.width]
    tap, end = wide_tap(frames)
    hold = next(i for i in range(end, len(frames)) if frames[i].down)
    actual = tuple(f.screen_peak >= THRESHOLD for f in frames)
    full_ordinary, full_timed = refit(start, frames, channels)
    if any(screen != actual for screen in (visible(start, frames, channels),
                                           full_ordinary.screen, full_timed.screen)):
        raise ValueError(f"{name}: full strip disagrees with recorded screen activity")
    for hidden, keep in masks(channels, c, rows):
        fixed = visible(start, frames, keep)
        ordinary, timed = refit(start, frames, keep)
        if timed.screen != ordinary.screen:
            raise ValueError(f"{name}: score provisional changes separately")
        for gesture, begin, stop in (("tap", tap, end), ("hold", hold, len(frames))):
            before, after = frames[begin - 1], frames[begin]
            changes = {j: after.samples[i] - before.samples[i] for i, j in enumerate(channels)}
            full = signal(channels, c, changes)
            masked = signal(keep, c, changes)
            fixed_drift = signal(keep, c, changes, full.drift)
            screens = (actual, fixed, timed.screen)
            counts = [sum(screen[begin:stop]) for screen in screens]
            delays = [first(screen, begin, stop) for screen in screens]
            if (any(screen[begin:stop] != actual[begin:stop] for screen in screens[1:])
                    or full.supported() != masked.supported()):
                print(name, gesture, "hide", hidden, "decision", start.rule.state, ordinary.state,
                      "active", counts, "delay", delays, "extra", full.extra, masked.extra)
            yield gesture, full, fixed_drift, masked


def main():
    complete = []
    print("Experiment 72 gains: scan, recorded screen peak, ordinary replay peak")
    for name, start, frames, _ in recordings():
        for scan, *_ in gained_onsets(start, frames):
            i = scan - frames[0].scan
            print(name, scan, frames[i].screen_peak, control(start, frames).peaks[i])
        if start.width == 40 and (c := target(start)) is not None:
            complete.append((name, start, frames, c))

    for rows in (3, 2):
        print(f"{len(complete)} starts, keep {rows} rows")
        signals = [s for case in complete for s in compare(*case, rows)]
        for gesture in ("tap", "hold"):
            group = [values for label, *values in signals if label == gesture]
            print(gesture, len(group), "largest median change",
                  max(abs(original.drift - masked.drift) for original, _, masked in group),
                  "supported (full, fixed median, masked)",
                  [sum(s.supported() for s in column) for column in zip(*group)],
                  "classification changes from median alone",
                  sum(fixed.supported() != masked.supported() for _, fixed, masked in group))


if __name__ == "__main__":
    main()
