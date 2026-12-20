"""Check and summarize fixed-baseline captures without retaining the entire run."""

import argparse
from dataclasses import dataclass
import gzip
from pathlib import Path
import re
import struct

from lab.coordinates import GRID, PITCH, THRESHOLD
from lab.reports import unpack_point

CHANNELS = 141
BEZEL = 140
HOME_FLAG = 1 << 31
SCANS = 64
WORDS = 2 + 2 * CHANNELS + SCANS * 8


@dataclass(frozen=True)
class Frame:
    scan: int
    index: int
    point: tuple[int, int] | None
    home: bool
    channel: int
    peak: int
    bezel: int
    mask: int

    @property
    def kind(self):
        if self.home:
            return "both" if self.point else "bezel"
        return "screen" if self.point else "clear"

    @property
    def regions(self):
        return self.peak >= THRESHOLD, self.bezel >= THRESHOLD

    @property
    def bank(self):
        return 0 if self.index & 1 else 1


def bits(mask):
    while mask:
        lowest = mask & -mask
        yield lowest.bit_length() - 1
        mask ^= lowest


def decode(reply, expected, previous_index=None, *, separate=False):
    # Older bridges omit the number of blocks waiting behind this one and
    # the time (microseconds) to copy it from the controller.
    match = re.fullmatch(rf"/ (\d+) (\d+) (?:q(\d+) t(\d+) )?([0-9a-f]{{{WORDS * 8}}})", reply)
    if not match:
        raise ValueError("invalid drift record")
    observed, heartbeat = map(int, match.group(1, 2))
    pending, copy_us = map(int, match.group(3, 4)) if match[3] else (None, None)
    if pending is not None and (pending > 16 or copy_us == 0):
        raise ValueError("invalid drift queue depth or copy time")
    data = bytes.fromhex(match[5])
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
        if separate:
            point = unpack_point(report & ~HOME_FLAG)
            home = bool(report & HOME_FLAG)
            if home != (bezel >= THRESHOLD) or bool(point) != (peak >= THRESHOLD):
                raise ValueError(f"inconsistent independent report at {scan}")
        else:
            point = unpack_point(report)
            home = point == "bezel"
            if home:
                point = None
            if home != (bezel >= THRESHOLD and bezel >= peak):
                raise ValueError(f"inconsistent threshold report at {scan}")
        frame = Frame(scan, index, point, home, channel, peak, bezel, mask)
        if channel >= BEZEL or peak > maxima[frame.bank][channel] or mask >> CHANNELS:
            raise ValueError(f"invalid channel or peak at {scan}")
        if separate and point:
            # The block stores peaks and threshold bits, not all nine centroid weights.
            row, column = divmod(GRID.index(channel), 10)
            if (abs(point[0] - (column * PITCH + PITCH // 2)) > PITCH or
                    abs(point[1] - (row * PITCH + PITCH // 2)) > PITCH):
                raise ValueError(f"point outside peak neighborhood at {scan}")
        screen_bits = mask & ((1 << BEZEL) - 1)
        if (bool(screen_bits) != (peak >= THRESHOLD) or (screen_bits and not mask & (1 << channel))
                or bool(mask >> BEZEL) != (bezel >= THRESHOLD) or bool(mask) != bool(report)):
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
    return observed, heartbeat, maxima, frames, pending, copy_us


class Run:
    @classmethod
    def from_header(cls, line, first=1, last=None):
        header = re.fullmatch(r"(drift|bezel|short-bezel) (\d+)", line.strip())
        if not header:
            raise ValueError("missing initial heartbeat")
        return cls(int(header[2]), first, last, separate=header[1] == "bezel", short=header[1] == "short-bezel")

    def __init__(self, start, first=1, last=None, *, separate=False, short=False):
        self.baseline = 16 if short else 64
        if not self.baseline < start < self.block_end(1) or first < 1 or (last is not None and last < first):
            raise ValueError("invalid start or block range")
        self.separate = separate or short
        self.first, self.last = first, last
        self.heartbeat = start
        self.time = self.blocks = self.screen = self.bezel = self.both = 0
        self.start_time = self.stop_time = None
        self.max_pending = self.max_copy_us = self.max_lag = 0
        self.index = None
        self.previous = [0, 0]
        self.first_crossing = [None, None]
        self.maximum = [[0] * CHANNELS for _ in range(2)]
        self.samples = [[0] * CHANNELS for _ in range(2)]
        self.crossings = [[0] * CHANNELS for _ in range(2)]

    def block_end(self, block):
        return self.baseline + block * SCANS

    def block_for(self, scan):
        if scan <= self.baseline:
            raise ValueError("scan inside baseline")
        return 1 + (scan - self.baseline - 1) // SCANS

    def add(self, reply):
        observed, heartbeat, maxima, frames, pending, copy_us = decode(
            reply, self.block_end(self.blocks + 1), self.index, separate=self.separate)
        if observed <= self.time or heartbeat <= self.heartbeat:
            raise ValueError("reader or controller clock stopped or restarted")
        self.time, self.heartbeat = observed, heartbeat
        self.index = frames[-1].index
        self.blocks += 1
        if self.blocks < self.first or (self.last and self.blocks > self.last):
            return
        self.max_lag = max(self.max_lag, heartbeat - frames[-1].scan)
        if pending is not None:
            self.max_pending = max(self.max_pending, pending)
            self.max_copy_us = max(self.max_copy_us, copy_us)
        if self.start_time is None:
            self.start_time = observed
        self.stop_time = observed
        for bank, values in enumerate(maxima):
            self.maximum[bank] = list(map(max, self.maximum[bank], values))
        for f in frames:
            self.screen += f.point is not None
            self.bezel += f.home
            self.both += f.kind == "both"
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
        lines = [f"Scans {self.block_end(self.first - 1) + 1}–{self.block_end(stop)}  "
                 f"{self.screen} screen, {self.bezel} bezel reports",
                 f"Blocks {self.first}–{stop}  {self.span / 1e6:.3f} s between first and last observations"]
        if self.separate:
            lines[0] += f" ({self.both} simultaneous)"
        if self.max_copy_us:
            lines.append(f"Max pending {self.max_pending} blocks, max copy {self.max_copy_us / 1000:.1f} ms, "
                         f"max acquisition lag {self.max_lag} scans")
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
        self.winner_changes = self.region_changes = 0
        self.switches = self.screen = self.bezel = self.overlap = 0
        self.add(first)

    def add(self, frame):
        self.region_changes += frame.regions != self.last.regions
        self.winner_changes += (frame.bezel >= frame.peak) != (self.last.bezel >= self.last.peak)
        self.switches += frame.kind != self.last.kind
        self.last = frame
        self.screen += frame.point is not None
        self.bezel += frame.home
        if frame.peak > self.strongest.peak:
            self.strongest = frame
        self.bezel_peak = max(self.bezel_peak, frame.bezel)
        self.overlap += all(frame.regions)

    def summary(self):
        switches = "switch" if self.switches == 1 else "switches"
        peak = self.strongest
        location = f" on {peak.channel}" if peak.peak else ""
        comparison = ""
        if self.overlap:
            comparison = f", winner changes {self.winner_changes}, region changes {self.region_changes}"
        return (f"{self.first.scan}–{self.last.scan}  {self.first.kind} to {self.last.kind}, "
                f"{self.switches} {switches}, {self.screen} screen, {self.bezel} bezel, "
                f"overlap {self.overlap}, screen peak {peak.peak}{location}, bezel peak {self.bezel_peak}{comparison}")


def replay(path, first=1, last=None, around=None, contacts=False, *, on_bezel_report=None):
    contact = None
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        run = Run.from_header(log.readline(), first, last)
        if on_bezel_report is not None and not run.separate:
            raise ValueError("independent bezel reports required")
        if around is not None and (around <= run.block_end(first - 1) or (last and around > run.block_end(last))):
            raise ValueError("requested scan outside selected blocks")
        for line in log:
            end = re.fullmatch(r"end (\d+)", line.strip())
            if end:
                run.finish(int(end[1]))
                if around is not None and around > run.block_end(run.blocks):
                    raise ValueError("requested scan outside selected blocks")
                if log.read(1):
                    raise ValueError("unexpected data after final heartbeat")
                if contact:
                    print(contact.summary())
                return run
            if line.startswith("error "):
                raise ValueError(line.strip())
            frames = run.add(line.strip())
            if on_bezel_report is not None and frames:
                for f in frames:
                    on_bezel_report(f.scan, f.point, f.home)
            if contacts and frames:
                for f in frames:
                    if f.kind == "clear":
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
                        report = f"{f.point} + bezel" if f.kind == "both" else f.point or f.kind
                        print(f"{f.scan} {'AB'[f.bank]}  screen {f.channel}={f.peak}, bezel {f.bezel}, "
                              f"above {list(bits(f.mask))}, report {report}")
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
