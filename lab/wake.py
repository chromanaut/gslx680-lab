"""Replay the first compact report after each A4 light-sleep attempt."""

from dataclasses import dataclass
import gzip
from pathlib import Path
import re
from statistics import median
import sys

from lab.compact import Poll, parse_poll


COMMANDS = {"control": ">", "periodic": "[", "contact": "}", "touch": "]"}


@dataclass(frozen=True)
class Trial:
    cause: str
    level: int
    before: int
    elapsed: int
    poll: Poll

    def first_pulse(self, mode):
        if self.cause != "G":
            return False
        if mode == "periodic":
            return self.poll.scan == self.before + 6
        if mode == "contact":
            return self.poll.scan == self.before + 26 and self.poll.point == (320, 448)
        raise ValueError("first pulse requires a known scan schedule")


def parse(line, mode, previous=None):
    match = re.fullmatch(r"\$ ([GTR?]) ([01]) ([0-9a-f]{8}) (\d+) (< .+)", line)
    if not match:
        raise ValueError("invalid wake record")
    cause, level, before, elapsed, report = match.groups()
    poll = parse_poll(report, previous.poll if previous else None)
    trial = Trial(cause, int(level), int(before, 16), int(elapsed), poll)
    if trial.before <= 64 or trial.before > poll.scan or (previous and trial.before < previous.poll.scan):
        raise ValueError("invalid pre-sleep scan")
    if (mode == "periodic" and trial.before % 8 != 2) or (mode == "contact" and trial.before % 32 != 6):
        raise ValueError("unexpected sleep phase")
    start = poll.end_us - poll.duration_us - trial.elapsed
    if start < (previous.poll.end_us if previous else 0):
        raise ValueError("overlapping sleep attempts")
    return trial


def load(path):
    opener = gzip.open if path.suffix == ".gz" else open
    trials = []
    with opener(path, "rt", encoding="ascii") as f:
        mode = f.readline().strip()
        if mode not in COMMANDS:
            raise ValueError("unknown wake mode")
        for line in f:
            trials.append(parse(line.strip(), mode, trials[-1] if trials else None))
    if len(trials) != (1 if mode == "touch" else 12):
        raise ValueError("unexpected wake trial count")
    return mode, trials


def summarize(mode, trials):
    causes = [t.cause for t in trials]
    lines = [f"{mode}  {causes.count('G')} GPIO, {causes.count('T')} timer, "
             f"{causes.count('R')} rejected, {causes.count('?')} other"]
    if mode in ("contact", "periodic"):
        hits = sum(t.first_pulse(mode) for t in trials)
        lines.append(f"First scheduled pulse and matching scan  {hits}/{len(trials)}")
    if mode == "touch":
        lines.append(f"Report  {trials[0].poll.point or 'clear'}")
    elapsed = [t.elapsed for t in trials if t.cause in ("G", "T")]
    if elapsed:
        lines.append(f"Sleep call (ms)  median {median(elapsed) / 1000:.3f}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summarize(*load(Path(sys.argv[1]))))
