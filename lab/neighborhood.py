"""Inspect the eight physical neighbors around a held-start electrode."""

from lab.coordinates import THRESHOLD
from lab.peaks import NEIGHBORS


def support(start, frames):
    # Select the electrode before looking at the later hold. Avoid partial rings.
    target = max(range(start.width), key=lambda i: sum(b[i] for b in start.offsets))
    channel = start.channels[target]
    ring = NEIGHBORS[channel]
    if len(ring) != 8 or not set(ring).issubset(start.channels):
        return f"Channel {channel}: incomplete neighborhood"
    if not start.groups or start.rule.state + 1 >= frames[0].scan:
        return f"Channel {channel}: no settled correction before hold"
    initial = start.groups[0]
    neighbors = [start.channels.index(c) for c in ring]
    original = [i for i in neighbors if start.channels[i] in initial]
    needed = one = two = 0
    detail = ""
    for f in frames:
        values = [v + s for v, s in zip(f.samples, start.rule.shift, strict=True)]
        # Only score scans where this channel alone crosses the threshold
        # within the captured rows and needs its correction to do so.
        if (not f.down or f.samples[target] >= THRESHOLD or values[target] < THRESHOLD
                or sum(v >= THRESHOLD for v in values[:-1]) != 1):
            continue
        needed += 1
        first = any(values[i] >= 32 for i in original)
        pair = sum(values[i] >= 32 for i in neighbors) >= 2
        one += first
        two += pair
        if not detail and not (first and pair):
            detail = (f". First unsupported scan {f.scan}, screen {f.screen_peak}, "
                      f"strongest neighbor {max(values[i] for i in neighbors)}")
    return (f"Channel {channel}, shift {start.rule.shift[target]}, {len(original)} initial neighbors, "
            f"{needed} sole corrected scans, one original {one}, two of eight {two}{detail}")
