"""Compare single and confirmed heartbeat reads at the A3FF to A400 carry."""

import argparse
import gzip
from pathlib import Path
import re

SAMPLES = 4096


def summarize(lines, expected=SAMPLES):
    """Only two B4 words are written, so any other value is a bad read."""
    valid = {0xa3ff, 0xa400}
    seen = set()
    mixed = {0xa4ff: 0, 0xa300: 0}
    if len(lines) != expected:
        raise ValueError("incomplete rollover recording")
    for line in lines:
        match = re.fullmatch(r"/ ([0-9a-f]{8}) ([0-9a-f]{8})", line)
        if not match:
            raise ValueError("invalid rollover sample")
        first, confirmed = (int(word, 16) for word in match.groups())
        if first in mixed:
            mixed[first] += 1
        elif first not in valid:
            raise ValueError(f"unexpected first read {first:x}")
        if confirmed not in valid:
            raise ValueError(f"invalid confirmed heartbeat {confirmed:x}")
        seen.add(confirmed)
    if seen != valid:
        raise ValueError("did not observe both counter values")
    return (f"{expected} samples, first read A4FF {mixed[0xa4ff]}, A300 {mixed[0xa300]}, "
            "all confirmed reads valid")


def replay(path):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        return summarize(log.read().splitlines())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    print(replay(parser.parse_args().path))
