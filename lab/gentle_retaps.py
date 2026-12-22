"""Experiment 121. Compare the fixed Guard and Two24 rules on gentle retaps."""

import argparse
from pathlib import Path
from typing import NamedTuple

from lab.grid_onsets import Trial, matched, trials
from lab.held import ONSET_TRIALS
from lab.post_lift_neighbors import decisions


class Round(NamedTuple):
    trial: Trial
    proposals: tuple[int, ...]
    retries: tuple[int, ...]
    gains: tuple[int, ...]
    losses: tuple[int, ...]


def compare(path):
    """Keep experiment 116's independent timing and pair checks for both readers."""
    histories = []

    def replay(start, frames, distant):
        rows = list(decisions(start, frames))
        histories.append([(f.scan, row) for f, row in zip(frames, rows, strict=True)])
        return tuple(zip(*((r.ordinary, r.guard, r.two) for r in rows), strict=True))

    results = trials(path, model=replay)
    for trial, history in zip(results, histories, strict=True):
        after = [(scan, row) for scan, row in history if scan >= trial.lift]
        yield Round(trial, tuple(i for i, r in after if r.proposed),
                    tuple(i for i, r in after if r.retry),
                    tuple(i for i, r in after if r.two and not r.guard),
                    tuple(i for i, r in after if r.guard and not r.two))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    rounds = list(compare(parser.parse_args().log))
    for n, (row, (bottom, retap)) in enumerate(zip(rounds, ONSET_TRIALS, strict=True), 1):
        trial = row.trial
        print(n, "bottom" if bottom else "control", "retap" if retap else "lift only",
              "held", trial.center, "returned", trial.returned, "bottom scans", trial.reports,
              "reference peak", trial.reference, "live levels", trial.levels, trial.issue or "")
        print("  proposals", row.proposals, "partial retries", row.retries,
              "gained", row.gains, "lost", row.losses)
        for name, score in zip(("Five", "Guard", "Two24"), trial.scores, strict=True):
            print(" ", name, score)
    for i in (0, 2, 4):
        print("Pair", 1 + i // 2, "matched" if matched(rounds[i].trial, rounds[i + 1].trial) else "excluded")


if __name__ == "__main__":
    main()
