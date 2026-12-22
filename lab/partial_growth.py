"""Experiment 118. Require growth on the scan after a partial rise."""

from functools import partial

from lab.coordinates import NOISE
from lab.partial_witness import RULES as PREVIOUS, compare_history, delayed_neighbor, replay as witness


RULES = (*PREVIOUS, "Grow1", "Grow64")
replay = partial(witness, growth_limits=(1, NOISE))


def main():
    compare_history(replay, RULES)
    print("Peak growth, Home, corrected cells, false scans", *RULES)
    for growth in (0, 1, NOISE - 1, NOISE, 80):
        for home, cells, counts in delayed_neighbor(model=replay, growth=growth):
            print(growth, home, cells, *counts)


if __name__ == "__main__":
    main()
