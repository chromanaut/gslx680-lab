"""One opportunity to correct a stable negative step after a held start."""

from collections import deque

from coordinates import NOISE, THRESHOLD


CLOSED = 0xffff


class Recovery:
    def __init__(self, channels, *, stable=8, window=512):
        self.history = deque(maxlen=stable)
        self.last_scan = 64 + window
        self.shift = [0] * channels
        self.state = 0

    def step(self, scan, delta, status=None):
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
                changes = []
                for samples in zip(*self.history):
                    low, high = min(samples), max(samples)
                    stable = -1536 <= low and high <= -THRESHOLD and high - low <= NOISE
                    changes.append(-high - NOISE if stable else 0)
                count = sum(bool(c) for c in changes)
                if count > 12 or (status is not None and state == CLOSED):
                    self.state = CLOSED
                elif count >= 2 or (status is not None and state == scan):
                    self.state = scan
                    self.shift = changes
        if status is not None and self.state != state:
            raise ValueError(f"inconsistent recovery state at scan {scan}")
        return local
