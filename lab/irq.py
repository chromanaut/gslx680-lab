"""Replay GPIO9 edges and timed I2C reads from the A4 bridge."""

from dataclasses import dataclass
import gzip
from pathlib import Path
import re
from statistics import median
import sys

from lab.reports import unpack_point

COMMANDS = {"oem": "O", "control": ">", "periodic": "[", "touch": "]"}


@dataclass(frozen=True)
class Sample:
    start: int
    end: int
    level: int
    attempts: int
    header: int
    word: int
    edges: tuple[tuple[int, int], ...]

    def state(self, mode):
        if not self.attempts:
            return "unstable"
        if mode == "oem":
            # The first point can persist after the count drops to zero.
            if (self.header & 255) == 0:
                return "clear"
            return "key" if self.word & 0xf000 else "screen"
        point = unpack_point(self.word)
        return "screen" if isinstance(point, tuple) else point or "clear"

    def rise(self):
        # A rise during the I2C transaction cannot have triggered this read.
        rises = [t for t, high in self.edges if high]
        if len(rises) == 1 and rises[0] <= self.start:
            return rises[0]
        return None


def parse(reply):
    if not re.fullmatch(r"\^ \d+ \d+ [01] [0-4](?: [0-9a-f]{8}){2}(?: \d+:[01]){0,32}", reply):
        raise ValueError("invalid IRQ record")
    _, start, end, level, attempts, header, word, *events = reply.split()
    edges = tuple((int(e[:-2]), int(e[-1])) for e in events)
    return Sample(int(start), int(end), int(level), int(attempts), int(header, 16), int(word, 16), edges)


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as f:
        mode = f.readline().strip()
        if mode not in COMMANDS:
            raise ValueError("invalid IRQ mode")
        samples = [parse(line.strip()) for line in f]
    if not samples:
        raise ValueError("empty IRQ capture")
    end = last_edge = 0
    scan, word = 0, None
    for s in samples:
        if not end <= s.start < s.end:
            raise ValueError("invalid IRQ read timing")
        end = s.end
        for t, _ in s.edges:
            if t <= last_edge:
                raise ValueError("out-of-order IRQ edges")
            last_edge = t
        if mode != "oem" and s.attempts:
            if s.header <= 64 or s.header < scan or (s.header == scan and word != s.word):
                raise ValueError("invalid independent report sequence")
            scan, word = s.header, s.word
            unpack_point(word)
    return mode, samples


def summarize(mode, samples):
    edges = [edge for s in samples for edge in s.edges]
    widths = [b - a for (a, x), (b, y) in zip(edges, edges[1:]) if x and not y]
    rises = sum(level for _, level in edges)
    linked = [s for s in samples if s.rise() is not None and s.attempts]
    states = [s.state(mode) for s in linked]
    span = samples[-1].end - samples[0].start
    busy = sum(s.end - s.start for s in samples)
    lines = [f"{mode}  {len(samples)} reads, {sum(not s.attempts for s in samples)} unstable, "
             f"{busy / span:.1%} of time in reads",
             f"GPIO9  {rises} rising, {len(edges) - rises} falling, {len(widths)} complete pulses"]
    if widths:
        lines.append(f"High time (us)  min {min(widths)}  median {median(widths):g}  max {max(widths)}")
    if linked:
        delays = [s.start - s.rise() for s in linked]
        lines.append(f"Rise to read (us)  median {median(delays):g}  max {max(delays)}")
        labels = ("screen", "key" if mode == "oem" else "bezel", "clear")
        lines.append(f"{len(linked)} stable reads with a preceding rise  " +
                     ", ".join(f"{states.count(k)} {k}" for k in labels))
        if mode == "periodic":
            lines.append(f"Scans divisible by eight  {sum(s.header % 8 == 0 for s in linked)}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summarize(*load(Path(sys.argv[1]))))
