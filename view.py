"""Generate an offline, interactive view of a GSL probe log."""

import argparse
from pathlib import Path

from lab.view import render


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    render(args.log, args.out)
