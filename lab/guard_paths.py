"""Experiment 122. Isolate Guard's distant and nearby correction histories."""

from lab.baseline import starts
from lab.below_threshold import ramps
from lab.centered_retaps import reference_values
from lab.combined_recovery import compare
from lab.coordinates import centroid
from lab.grid_onsets import matched, trials
from lab.guarded_retaps import grid_recordings
from lab.partial_neighbors import controls
from lab.paths import EXAMPLES
from lab.retap_reference import Reference
from lab.retap_rise_only import proposal_paths


RULES = ("Five", "Guard", "Far", "Near")


def steps(start, frames):
    """Give each choice its own last-clear history and the same publication checks."""
    refs = [Reference(True, distant_limit=24) for _ in RULES[1:]]
    stream = proposal_paths(start.channels, frames, pause_home=True)
    for f, (ordinary, far, near, paused) in zip(frames, stream, strict=True):
        samples = f.samples[:start.width]
        # Full Guard selects a proposal before checking it. A rejected
        # distant proposal never gets a second try through the nearby path.
        choices = far or near, far, near
        active = tuple(ref.step(samples, ordinary, extra, require_neighbor=paused)
                       for ref, extra in zip(refs, choices, strict=True))
        if ordinary and not all(active):
            raise ValueError("lost ordinary report")
        yield (ordinary, *active), choices


def replay(start, frames):
    return tuple(zip(*(row for row, _ in steps(start, frames)), strict=True))


def point(levels):
    return centroid(levels, levels.index(max(levels)))


def restored(start, frames):
    """Locate only added reports, on complete grids with untouched references."""
    if start.channels != tuple(range(141)):
        raise ValueError("need all screen electrodes and Home")
    for f, (row, choices) in zip(frames, steps(start, frames), strict=True):
        if row[0] or not any(row):
            continue
        positions = []
        for active, extra in zip(row[1:], choices, strict=True):
            if active:
                raw, shifts, _ = extra
                positions.append(point([raw[c] + shifts[c] for c in range(140)]))
            else:
                positions.append(None)
        target = point(reference_values(start, f)[:140]) if f.down else None
        yield f.scan, target, *positions


def full_grids():
    for exp, n, start, frames, *_ in grid_recordings():
        yield exp, n, start, frames
    for exp, device in ((116, "a4"), (121, "a4lite")):
        for n, (start, frames) in enumerate(list(starts("grid-onsets-" + device))[1::2], 1):
            yield exp, n, start, frames


def gentle(device, *, model=replay):
    rows = trials(EXAMPLES / f"grid-onsets-{device}.log.gz", model=lambda s, fs, _: model(s, fs))
    if any(r.issue for r in rows) or not all(matched(rows[i], rows[i + 1]) for i in (0, 2, 4)):
        raise ValueError("unmatched gentle retaps")
    return rows


def sweep(audit, rules):
    """Run the same recorded and simulated comparisons for each model."""
    print("Reference length, then active, early, late, split", *rules)
    for device in ("a4", "a4lite"):
        for n, row in enumerate(gentle(device, model=audit), 1):
            print(device, n, len(row.levels), *((s.scans, s.early, s.late, s.split) for s in row.scores))
    compare(audit, rules)
    for name, windows in (("Ramps", ramps(model=audit)), ("Delayed", controls(model=audit))):
        counts = [w[-1] for w in windows]
        print(name, len(counts), "windows, false scans", *rules, *map(sum, zip(*counts, strict=True)))


def main():
    gains = dict.fromkeys(RULES[2:], 0)
    losses = gains.copy()

    def audit(start, frames):
        columns = replay(start, frames)
        for name, column in zip(gains, columns[2:], strict=True):
            for guard, active in zip(columns[1], column, strict=True):
                if guard != active:
                    (gains if active else losses)[name] += 1
        return columns

    sweep(audit, RULES)
    print("Gained and lost scans against Guard including simulations", gains, losses)
    print("Extra reports on original grids: experiment, trial, scan, reference, Guard, Far, Near")
    for exp, n, start, frames in full_grids():
        for change in restored(start, frames):
            print(exp, n, *change)


if __name__ == "__main__":
    main()
