"""Experiment 99. Check retap continuation against the last clear screen scan."""

from lab.centered_retaps import Sample
from lab.guarded_retaps import controls, grid_trials, pulse_trials, quiet_scans
from lab.recovery_rebounds import groups
from lab.retap_continuation import cases
from lab.retap_rises import candidates, checks, evidence, perturbed_trials, totals


RULES = ("Onset only", "Two", "Three", "Strong")


def replay(channels, frames):
    """Keep ordinary reports. Only extra reports need evidence against a clear scan."""
    width = len(channels) - (channels[-1] == 140)
    last_clear = [None] * len(RULES)
    reports = []
    for i, (ordinary, extra) in enumerate(candidates(channels, frames)):
        row = [ordinary] * len(RULES)
        if extra is not None:
            raw, shift = extra
            # Each rule can end its press on a different scan.
            for j, anchor in enumerate(last_clear):
                if anchor is None:
                    continue
                signal = evidence(raw, shift, frames[anchor].samples[:width])
                two, three, strong = checks(*signal)
                # All four use Three on the first scan after a clear.
                row[j] = three if anchor == i - 1 else (True, two, three, strong)[j]
        for j, down in enumerate(row):
            if not down:
                last_clear[j] = i
        reports.append(tuple(row))
    return reports


def measure(channels, frames, tap):
    begin, end = tap
    rows = replay(channels, frames)
    if any(any(row) for row in rows[end:]) or any(len(set(row)) > 1 for row in rows[:begin]):
        raise ValueError("changed reports outside retap")
    counts = []
    for column in zip(*rows[begin:end], strict=True):
        active = [i for i, down in enumerate(column) if down]
        if active and active[-1] - active[0] + 1 != len(active):
            raise ValueError("split retap")
        counts.append(len(active))
    return tuple(counts) if counts else (0,) * len(RULES)


def original():
    for name, start, frames, _ in cases():
        for f, row in zip(frames, replay(start.channels, frames), strict=True):
            if len(set(row)) > 1:
                yield name, f.scan, row


def disturb(channels, frames, start, changes, length, *, model=replay):
    """Replace the chosen cells, keeping all other measured samples and timing."""
    trial = frames.copy()
    for i in range(start, start + length):
        f = frames[i]
        values = tuple(changes.get(c, v) for c, v in zip(channels, f.samples, strict=True))
        trial[i] = Sample(f.scan, values)
    return model(channels, trial)


def injections(*, model=replay):
    """Revisit release scans and the early triggers from experiment 98."""
    for trial, (channels, frames, tap) in enumerate(controls(), 1):
        rows = model(channels, frames)
        for i, raw, shift in quiet_scans(channels, frames, tap):
            if any(rows[i]):
                raise ValueError("expected a clear scan")
            tail = rows[i - 1][0]
            for size in range(1, 5 if tail else 4):
                for group in groups(shift, size):
                    if not tail:
                        # Only the original Three onsets can start a contact.
                        signal = evidence(raw | dict.fromkeys(group, 0), shift, frames[i - 1].samples[:-1])
                        if not checks(*signal)[1]:
                            continue
                    for length in ((1, 3) if tail else (1,)):
                        changed = disturb(channels, frames, i, dict.fromkeys(group, 0),
                                          length, model=model)
                        end = i + length
                        if changed[:i] != rows[:i] or changed[end:] != rows[end:]:
                            raise ValueError("changed reports outside the disturbance")
                        scans = tuple(map(sum, zip(*changed[i:end], strict=True)))
                        yield trial, frames[i].scan, tail, size, length, scans


def margin(*, model=replay):
    """Vary a fourth reading on the closest three-cell miss in Lite trial 3."""
    channels, frames, tap = list(controls())[1]
    i = tap[1]
    sample = frames[i].samples[channels.index(62)]
    if frames[i].scan != 524 or sample != -606:
        raise ValueError("unexpected release sample")
    for bump in (0, 6, 7):
        changes = {67: 0, 72: 0, 77: 0, 62: sample + bump}
        rows = disturb(channels, frames, i, changes, 1, model=model)
        if any(any(row) for row in rows[i + 1:]):
            raise ValueError("unexpected activity after disturbance")
        yield bump, rows[i]


def main():
    print(*RULES)
    grid = [measure(ch, fs, tap) for _, _, ch, fs, tap in grid_trials()]
    pulse = [measure(*trial) for trial in pulse_trials()]
    print("Lite", totals(grid))
    print("Marked", totals(pulse))
    print("Controls", [measure(*trial) for trial in controls()])
    print("Original starts, different scans", *original())
    for label, trial in perturbed_trials():
        print(label, measure(*trial))
    returns = list(injections())
    print("Early onsets (control, scan)", [(n, scan) for n, scan, tail, *_ in returns if not tail])
    for length in (1, 3):
        for size in (1, 2, 3, 4):
            rows = [row for _, _, tail, n, span, row in returns if tail and n == size and span == length]
            print("Cells:", size, "duration:", length, "(extensions, scans)", totals(rows))
    print("Fourth cell (added counts, reports)", *margin())


if __name__ == "__main__":
    main()
