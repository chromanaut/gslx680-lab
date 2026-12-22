"""Experiment 119. Confirm a partial rise with movement on adjacent electrodes."""

from functools import partial

from lab.coordinates import NOISE
from lab.partial_growth import RULES as PREVIOUS, replay as growth_replay
from lab.partial_witness import compare_history, delayed_neighbor, quiet_lifts


RULES = (*PREVIOUS, "Two24", "Three24", "Two64")
replay = partial(growth_replay, neighbor_limits=((2, 24), (3, 24), (2, NOISE)))


def controls(growths=(0, 1, NOISE - 1, NOISE, 80), *, model=replay):
    """Repeat the peak sweep, then broaden both the flat and rising signals."""
    lifts = quiet_lifts()
    for growth in growths:
        changes = [()]
        if growth in (0, 80):
            changes.extend([((63, 40),), ((63, 80), (73, 80))])
        for additional in changes:
            windows = delayed_neighbor(model=model, growth=growth, additional=additional, lifts=lifts)
            for home, cells, counts in windows:
                yield growth, additional, home, cells, counts


def main():
    compare_history(replay, RULES)
    print("Peak growth, added rises, Home, corrected cells, false scans", *RULES)
    for growth, additional, home, cells, counts in controls():
        print(growth, additional, home, cells, *counts)


if __name__ == "__main__":
    main()
