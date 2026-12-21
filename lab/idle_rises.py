"""Experiment 72. Measure observed local rises without injecting rebounds."""

from dataclasses import dataclass
from itertools import pairwise

from lab.baseline import starts
from lab.coordinates import NOISE
from lab.peaks import NEIGHBORS
from lab.retap_timing import onset, pairs, replay, rises
from lab.short_gap import model, recordings, replay as control


IDLE = {
    "Lite, two rows": ("held-idle", "recovery-idle", "recovery-idle-2", "recovery-idle-3",
                       "six-idle", "join-idle", "five-idle", "lite-combined-idle"),
    "A4, two rows": ("combined-idle", "short-idle-a4", "second-idle-a4"),
    "A4, four rows": ("neighborhood-idle-a4", "follow-idle-a4"),
}
EDGE = "neighborhood-idle-a4-edge"


def geometry(channels):
    """Keep physical adjacency even when the recording cuts through a row group."""
    seen = set(channels)
    return {c: tuple(j for j in NEIGHBORS[c] if j in seen) for c in channels}


def strongest_pair(change, near):
    """Largest rise shared by two adjacent electrodes in this transition."""
    return max(min(change[c], change[j]) for c in near for j in near[c] if c < j)


@dataclass
class Counts:
    segments: int = 0
    transitions: int = 0
    reports: int = 0
    centers: int = 0
    complete: int = 0
    raw_max: int = 0
    raw_pairs: int = 0
    local_max: float = 0
    pair_max: float = 0
    local_pairs: int = 0
    supported: int = 0

    def add(self, start, frames):
        channels = start.channels[:start.width]
        near = geometry(channels)
        complete = sum(len(near[c]) == len(NEIGHBORS[c]) for c in channels)
        self.segments += 1
        self.reports += sum(f.point is not None for f in frames)
        for before, after in pairwise(frames):
            if after.scan != before.scan + 1:
                raise ValueError("need consecutive scans within a single startup")
            old, new = before.samples[:start.width], after.samples[:start.width]
            raw = {c: y - x for c, x, y in zip(channels, old, new, strict=True)}
            local = rises(channels, new, old)
            self.transitions += 1
            self.centers += len(channels)
            self.complete += complete
            self.raw_max = max(self.raw_max, max(raw.values()))
            self.raw_pairs += strongest_pair(raw, near) >= NOISE // 2
            self.local_max = max(self.local_max, max(local.values()))
            pair = strongest_pair(local, near)
            self.pair_max = max(self.pair_max, pair)
            self.local_pairs += pair >= NOISE // 2
            # Count each transition once. Test the rise pattern alone, even
            # without a proposed shift or an above-threshold corrected peak.
            if pair >= NOISE:
                self.supported += any(
                    local[c] >= NOISE and max(local[j] for j in near[c]) >= NOISE
                    and sum(local[j] >= NOISE // 2 for j in near[c]) >= 2
                    for c in channels)


def gained_onsets(start, frames):
    """First scan of each new Sustained contact absent from the ordinary path."""
    ordinary = control(start, frames)
    timed = replay(start, frames, ordinary)["Sustained"]
    provisional = model(start.channels, frames[0].scan - 1, allowance=NOISE)
    channels = start.channels[:start.width]
    near = geometry(channels)
    previous = None
    active = False
    for f, down, original in zip(frames, timed.screen, ordinary.screen, strict=True):
        raw = f.samples[:start.width]
        if down and not active and not original:
            # Select the strongest qualified peak, then the lowest channel
            # numbers for ties. Count one onset even with multiple partners.
            eligible = pairs(channels, raw, previous, provisional.shift[:start.width])
            pair, peak, smaller, extra = min(
                (p for p in eligible if onset("Sustained", p[2], p[3])),
                key=lambda p: (-p[1], p[0]))
            c = pair[0]
            yield f.scan, pair, peak, smaller, extra[0], len(near[c]), len(NEIGHBORS[c])
        active = down
        previous = raw
        provisional.step(f.scan, f.samples)


def summarize(names):
    counts = Counts()
    for name in names:
        for start, frames in starts(name):
            counts.add(start, frames)
    return counts


def windows(frames, tap):
    """Split reference-clear gaps without counting transitions across contacts."""
    begin, end = tap
    lift = next(i for i, f in enumerate(frames) if not f.down)
    gap = frames[lift:begin]
    after = frames[end:end + 24]
    if len(gap) < 2 or len(after) != 24 or any(f.down for f in gap + after):
        raise ValueError("need clear samples before and after the tap")
    # Share one endpoint, never a transition.
    return gap[:-1], gap[-2:], after


def main():
    for group, names in IDLE.items():
        print(group, summarize(names))
    print("Possible edge contact, separate", summarize([EDGE]))

    gap, last, post = Counts(), Counts(), Counts()
    print("New onset: scan, pair, corrected peak, smaller rise, other rise, neighbors seen, total")
    for name, start, frames, tap in recordings():
        if tap:
            earlier, final, after = windows(frames, tap)
            gap.add(start, earlier)
            last.add(start, final)
            post.add(start, after)
        for event in gained_onsets(start, frames):
            print(name, event)
    print("Within lift gap, except last transition", gap)
    print("Last transition before tap", last)
    print("After tap", post)


if __name__ == "__main__":
    main()
