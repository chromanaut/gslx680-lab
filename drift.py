"""Check and summarize fixed-baseline captures without retaining the entire run."""

import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path
import re
import struct

from coordinates import THRESHOLD
from reports import unpack_point

CHANNELS = 141
BEZEL = 140
SCANS = 64
WORDS = 2 + 2 * CHANNELS + SCANS * 8


@dataclass(frozen=True)
class Frame:
    scan: int
    index: int
    point: tuple[int, int] | str | None
    channel: int
    peak: int
    bezel: int
    mask: int

    @property
    def kind(self):
        if self.point is None:
            return "clear"
        return "bezel" if self.point == "bezel" else "screen"

    @property
    def bank(self):
        return 0 if self.index & 1 else 1


def bits(mask):
    while mask:
        lowest = mask & -mask
        yield lowest.bit_length() - 1
        mask ^= lowest


def decode(reply, expected, previous_index=None):
    match = re.fullmatch(rf"/ (\d+) (\d+) ([0-9a-f]{{{WORDS * 8}}})", reply)
    if not match:
        raise ValueError("invalid drift record")
    observed, heartbeat = map(int, match.group(1, 2))
    data = bytes.fromhex(match[3])
    end, checksum, *words = struct.unpack(f"<{WORDS}I", data)
    if end != expected or not end <= heartbeat <= end + 3 * SCANS:
        raise ValueError(f"expected drift block ending at {expected}, got {end} with heartbeat {heartbeat}")
    if ((end + sum(words)) & 0xffffffff) != checksum:
        raise ValueError(f"bad checksum at scan {end}")

    maxima = (words[:CHANNELS], words[CHANNELS:2 * CHANNELS])
    frames = []
    for scan, offset in enumerate(range(2 * CHANNELS, len(words), 8), end - SCANS + 1):
        report, screen, sensor = words[offset:offset+3]
        channel, peak = divmod(screen, 65536)
        index = sensor & 0xffff
        bezel = (sensor >> 16) - (65536 if sensor >> 31 else 0)
        mask = sum(word << (32 * i) for i, word in enumerate(words[offset+3:offset+8]))
        if index > 3 or (previous_index is not None and index != (previous_index + 1) % 4):
            raise ValueError(f"scan index discontinuity at {scan}")
        previous_index = index
        frame = Frame(scan, index, unpack_point(report), channel, peak, bezel, mask)
        if channel >= BEZEL or peak > maxima[frame.bank][channel] or mask >> CHANNELS:
            raise ValueError(f"invalid channel or peak at {scan}")
        screen_bits = mask & ((1 << BEZEL) - 1)
        if (bool(screen_bits) != (peak >= THRESHOLD) or (screen_bits and not mask & (1 << channel))
                or bool(mask >> BEZEL) != (bezel >= THRESHOLD) or bool(mask) != bool(report)
                or (frame.point == "bezel") != (bezel >= THRESHOLD and bezel >= peak)):
            raise ValueError(f"inconsistent threshold report at {scan}")
        frames.append(frame)

    for bank, values in enumerate(maxima):
        rows = [f for f in frames if f.bank == bank]
        seen = 0
        for f in rows:
            seen |= f.mask
        if (max(values) > 32767 or max(values[:BEZEL]) != max(f.peak for f in rows)
                or values[BEZEL] != max(0, max(f.bezel for f in rows))
                or seen != sum(1 << i for i, value in enumerate(values) if value >= THRESHOLD)):
            raise ValueError(f"inconsistent maxima at scan {end}")
    return observed, heartbeat, maxima, frames


class Run:
    def __init__(self, start, first=1, last=None):
        if not 65 <= start < 128 or first < 1 or (last is not None and last < first):
            raise ValueError("invalid start or block range")
        self.first, self.last = first, last
        self.heartbeat = start
        self.time = self.blocks = self.screen = self.bezel = 0
        self.start_time = self.stop_time = None
        self.index = None
        self.previous = [0, 0]
        self.first_crossing = [None, None]
        self.maximum = [[0] * CHANNELS for _ in range(2)]
        self.samples = [[0] * CHANNELS for _ in range(2)]
        self.crossings = [[0] * CHANNELS for _ in range(2)]

    def add(self, reply):
        observed, heartbeat, maxima, frames = decode(reply, (self.blocks + 2) * SCANS, self.index)
        if observed <= self.time or heartbeat <= self.heartbeat:
            raise ValueError("reader or controller clock stopped or restarted")
        self.time, self.heartbeat = observed, heartbeat
        self.index = frames[-1].index
        self.blocks += 1
        if self.blocks < self.first or (self.last and self.blocks > self.last):
            return
        if self.start_time is None:
            self.start_time = observed
        self.stop_time = observed
        for bank, values in enumerate(maxima):
            self.maximum[bank] = list(map(max, self.maximum[bank], values))
        for f in frames:
            self.screen += isinstance(f.point, tuple)
            self.bezel += f.point == "bezel"
            bank = f.bank
            for channel in bits(f.mask):
                self.samples[bank][channel] += 1
            for channel in bits(f.mask & ~self.previous[bank]):
                self.crossings[bank][channel] += 1
                if self.first_crossing[bank] is None:
                    self.first_crossing[bank] = f.scan
            self.previous[bank] = f.mask
        return frames

    def finish(self, final):
        if final <= self.heartbeat:
            raise ValueError("controller stopped or restarted before final status")
        if self.blocks < (self.last or self.first):
            raise ValueError("incomplete block range")

    @property
    def span(self):
        # Elapsed reader time from the first selected block observation to the last.
        return 0 if self.start_time is None else self.stop_time - self.start_time

    def summary(self):
        stop = self.last or self.blocks
        lines = [f"Scans {self.first * SCANS + 1}–{(stop + 1) * SCANS}  "
                 f"{self.screen} screen, {self.bezel} bezel reports",
                 f"Blocks {self.first}–{stop}  {self.span / 1e6:.3f} s between first and last observations"]
        for bank, values in enumerate(self.maximum):
            peak = max(values[:BEZEL])
            lines.append(f"{'AB'[bank]}  screen peak {peak} on channel {values.index(peak)}, "
                         f"bezel peak {values[BEZEL]}, {sum(self.crossings[bank])} channel crossings")
            if self.first_crossing[bank] is not None:
                lines[-1] += f", first at scan {self.first_crossing[bank]}"
        return "\n".join(lines)


class Contact:
    """One uninterrupted run of non-clear scans, including changes of region."""

    def __init__(self, first):
        self.first = self.last = self.strongest = first
        self.bezel_peak = first.bezel
        self.switches = self.screen = self.overlap = 0
        self.add(first)

    def add(self, frame):
        self.switches += frame.kind != self.last.kind
        self.last = frame
        self.screen += frame.kind == "screen"
        if frame.peak > self.strongest.peak:
            self.strongest = frame
        self.bezel_peak = max(self.bezel_peak, frame.bezel)
        self.overlap += frame.peak >= THRESHOLD and frame.bezel >= THRESHOLD

    def summary(self):
        switches = "switch" if self.switches == 1 else "switches"
        count = self.last.scan - self.first.scan + 1
        peak = self.strongest
        location = f" on {peak.channel}" if peak.peak else ""
        return (f"{self.first.scan}–{self.last.scan}  {self.first.kind} to {self.last.kind}, "
                f"{self.switches} {switches}, {self.screen} screen, {count - self.screen} bezel, "
                f"overlap {self.overlap}, screen peak {peak.peak}{location}, bezel peak {self.bezel_peak}")


def replay(path, first=1, last=None, around=None, contacts=False):
    contact = None
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        header = re.fullmatch(r"drift (\d+)", log.readline().strip())
        if not header:
            raise ValueError("missing initial heartbeat")
        run = Run(int(header[1]), first, last)
        if around is not None and (around <= first * SCANS or (last and around > (last + 1) * SCANS)):
            raise ValueError("requested scan outside selected blocks")
        for line in log:
            end = re.fullmatch(r"end (\d+)", line.strip())
            if end:
                run.finish(int(end[1]))
                if around is not None and around > (run.blocks + 1) * SCANS:
                    raise ValueError("requested scan outside selected blocks")
                if log.read(1):
                    raise ValueError("unexpected data after final heartbeat")
                if contact:
                    print(contact.summary())
                return run
            if line.startswith("error "):
                raise ValueError(line.strip())
            frames = run.add(line.strip())
            if contacts and frames:
                for f in frames:
                    if f.point is None:
                        if contact:
                            print(contact.summary())
                            contact = None
                    elif contact is None:
                        contact = Contact(f)
                    else:
                        contact.add(f)
            if around is not None and frames:
                for f in frames:
                    if abs(f.scan - around) <= 4:
                        print(f"{f.scan} {'AB'[f.bank]}  screen {f.channel}={f.peak}, bezel {f.bezel}, "
                              f"above {list(bits(f.mask))}, report {f.point or 'clear'}")
    raise ValueError("incomplete capture, missing final heartbeat")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--blocks", type=int, nargs=2, metavar=("FIRST", "LAST"), help="inclusive, starting at 1")
    parser.add_argument("--around", type=int, metavar="SCAN", help="show nine scans around a crossing")
    parser.add_argument("--contacts", action="store_true", help="summarize each run of non-clear scans")
    parser.add_argument("--channels", action="store_true", help="include each channel in both buffers")
    args = parser.parse_args()
    run = replay(args.path, *(args.blocks or ()), around=args.around, contacts=args.contacts)
    print(run.summary())
    if args.channels:
        print("buffer,channel,peak,samples_at_threshold_or_higher,crossings")
        for b in range(2):
            for i in range(CHANNELS):
                print("AB"[b], i, run.maximum[b][i], run.samples[b][i], run.crossings[b][i], sep=",")
