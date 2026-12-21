"""One opportunity to correct a stable negative step after a held start."""

from collections import deque

from lab.coordinates import NOISE, THRESHOLD


CLOSED = 0xffff


class Recovery:
    def __init__(self, channels, *, stable=8, window=512, join=False, bezel=None, baseline=64):
        self.bezel = bezel  # index within the recorded channels, if independently recoverable
        self.join = join
        self.history = deque(maxlen=stable)
        self.last_scan = baseline + window
        self.shift = [0] * channels
        self.state = 0

    def changes(self):
        return self.stable_changes(NOISE)

    def stable_changes(self, span, *, history=None):
        # The residual margin stays fixed when comparing stability limits.
        if history is None:
            history = self.history
        for samples in zip(*history):
            low, high = min(samples), max(samples)
            stable = -1536 <= low and high <= -THRESHOLD and high - low <= span
            yield -high - NOISE if stable else 0

    def step(self, scan, delta, status=None, *, overflow=False):
        """Return the corrected peak in the observed channels, then update for the next scan."""
        local = max(d + shift for d, shift in zip(delta, self.shift, strict=True))
        peak = max(0, local)
        if status is not None:
            # The controller also sees the channels outside our two recorded rows.
            state, full = divmod(status, 65536)
            if full < peak:
                raise ValueError("controller peak below recorded channels")
            peak = full
        if not self.state:
            self.history.append(delta)
            if peak >= THRESHOLD or scan > self.last_scan:
                self.state = CLOSED
            elif len(self.history) == self.history.maxlen:
                changes = list(self.changes())
                count = sum(bool(c) for c in changes)
                if count > 12 or (status is not None and state == CLOSED):
                    self.state = CLOSED
                elif (count >= 2 or (self.bezel is not None and changes[self.bezel])
                      or (status is not None and state == scan)):
                    self.state = scan
                    self.shift = changes
        elif (self.join and scan == self.state + 1 and scan <= self.last_scan
              and peak < THRESHOLD and not overflow):
            self.history.append(delta)
            combined = [old or new for old, new in zip(self.shift, self.changes(), strict=True)]
            if sum(map(bool, combined)) <= 12:
                self.shift = combined
        if status is not None and self.state != state:
            raise ValueError(f"inconsistent recovery state at scan {scan}")
        return local
