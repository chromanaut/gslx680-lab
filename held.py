"""Compare reports with sensor readings relative to an untouched startup."""

import argparse
from dataclasses import dataclass, replace
import gzip
from itertools import groupby
from pathlib import Path
import re
import struct

from coordinates import THRESHOLD
from recovery import CLOSED, Recovery
from reports import unpack_point


MODES = {
    "idle": "(", "touch": "(",
    "recover-idle": "{", "recover-touch": "{", "recover-window": "{",
    "five-idle": ".", "five-window": ".",
    "join-idle": "#", "join-window": "#",
    "six-idle": "|", "six-touch": "|", "six-window": "|",
}
LABELS = {
    "(": "", "{": "recovery ", "|": "six-scan recovery ",
    "#": "join recovery ", ".": "five-scan recovery ",
}
STABLE_SCANS = {"|": 6, "#": 6, ".": 5}


@dataclass(frozen=True)
class Frame:
    scan: int
    point: tuple[int, int] | str | None
    peak: int   # strongest center channel relative to the untouched reference
    delta: int  # strongest center channel relative to the running baseline
    low: int    # most negative difference in the same rows
    raw: int    # peak before correction
    samples: tuple[int, ...]  # original differences for timing projections
    full: int | None          # controller peak over the entire array, when recorded

    @property
    def down(self):
        return self.peak >= THRESHOLD


def lift_groups(trace):
    if not re.fullmatch(r"\d+ \d+( [0-9a-f]{8}){2,12}", trace):
        raise ValueError("invalid correction trace")
    first, total, *words = trace.split()
    first, total = int(first), int(total)
    overflow = total == 13
    pairs = [divmod(int(word, 16), 65536) for word in words]
    if (not 2 <= first <= len(pairs) or len(pairs) != (first if overflow else total)
            or len(dict(pairs)) != len(pairs)
            or any(channel > 140 or not 116 <= amount <= 1472 for channel, amount in pairs)
            or sorted(pairs[:first]) != pairs[:first] or sorted(pairs[first:]) != pairs[first:]):
        raise ValueError("invalid correction groups")
    return dict(pairs[:first]), dict(pairs[first:]), overflow


class Start:
    def __init__(self, reply, reference=None, *, tag="(", model=False):
        self.tag = tag
        self.recover = tag != "("
        self.model = model
        self.rule = None
        self.groups = None
        if tag in STABLE_SCANS:
            self.rule = Recovery(20, stable=STABLE_SCANS[tag], window=1024, join=tag in ("#", "."))
        elif self.recover or model:
            self.rule = Recovery(20)
        if not reply.startswith(tag) or not re.fullmatch(r" [0-3]( [0-9a-f]{8}){40}", reply[1:]):
            raise ValueError("invalid startup sums")
        _, index, *words = reply.split()
        self.index = int(index)
        sums = [int(word, 16) for word in words]
        if max(sums) > 32 * 65535:
            raise ValueError("invalid baseline sum")
        means = [(value + 16) >> 5 for value in sums]
        self.means = (means[:20], means[20:])
        self.offsets = [[a - b for a, b in zip(current, clean)]
                        for current, clean in zip(self.means, reference or self.means)]
        self.scan = self.heartbeat = 64
        self.decision = None

    def frame(self, reply):
        reply, marker, trace = reply.partition(" + ")
        size = 12 if self.recover else 11
        if not re.fullmatch(rf"\) \d+ \d+( [0-9a-f]{{8}}){{{size}}}", reply):
            raise ValueError("invalid held frame")
        _, scan, live, point, *words = reply.split()
        scan, live = int(scan), int(live)
        if scan != self.scan + 1 or not scan <= live < scan + 7 or live < self.heartbeat:
            raise ValueError("missed or stale scan")
        self.scan, self.heartbeat = scan, live
        # B8 is the index before two warm-up changes. Odd indices select A.
        bank = 0 if (self.index + scan) & 1 else 1
        status = int(words.pop(0), 16) if self.recover else None
        delta = struct.unpack("<20h", struct.pack("<10I", *(int(w, 16) for w in words)))
        peak = max(d + offset for d, offset in zip(delta, self.offsets[bank]))
        report = unpack_point(int(point, 16))
        if max(delta) >= THRESHOLD and report is None:
            raise ValueError("missing report above running threshold")
        follow = self.rule is not None and self.rule.join and scan == self.rule.state + 1
        if bool(marker) != follow:
            raise ValueError("missing or unexpected correction trace")
        overflow = False
        if follow:
            initial, late, overflow = lift_groups(trace)
            if (late or overflow) and (report is not None or scan > self.rule.last_scan):
                raise ValueError("late correction after contact or expiry")
            if self.rule.shift != [initial.get(c, 0) for c in range(60, 80)]:
                raise ValueError("initial corrections disagree with recorded channels")
            self.groups = initial, late, overflow
        effective = self.rule.step(scan, delta, status, overflow=overflow) if self.rule else max(delta)
        if follow:
            combined = initial | late
            if self.rule.shift != [combined.get(c, 0) for c in range(60, 80)]:
                raise ValueError("late corrections disagree with recorded channels")
        if self.rule and self.rule.state and self.decision is None:
            self.decision = scan
        if self.recover and ((status & 0xffff) >= THRESHOLD) != (report is not None):
            raise ValueError("controller peak and report disagree")
        if self.model:
            # Project detection only. The unrecorded rows preclude a full centroid.
            report = "screen" if effective >= THRESHOLD else None
        return Frame(scan, report, peak, effective, min(delta), max(delta), delta,
                     status & 0xffff if self.recover else None)


def wait_for(start, read, down, count):
    frames = []
    streak = 0
    for _ in range(3200):
        f = start.frame(read(")"))
        frames.append(f)
        streak = streak + 1 if f.down == down else 0
        if streak == count:
            return frames
    raise ValueError(f"timed out waiting for {'contact' if down else 'release'}")


def check_tap(start, read, cue, trial):
    held = [start.frame(read(")")) for _ in range(24)]
    a, b = map(max, start.offsets)
    if min(a, b) < THRESHOLD or not all(f.down for f in held):
        raise ValueError("hold did not span startup")
    cue("Lift")
    released = wait_for(start, read, False, 24)
    cue("Tap the same spot once")
    waiting = wait_for(start, read, True, 1)
    tap = waiting[-1:] + wait_for(start, read, False, 24)
    clean, before, contacts = score_tap(held + released + waiting[:-1], tap)
    peak = max(f.peak for f in tap)
    delta = max(f.delta for f in tap if f.down)
    detail = ""
    if start.rule:
        raw = max(f.raw for f in tap if f.down)
        state = start.rule.state
        when = "none" if state in (0, CLOSED) else f"scan {state}"
        detail = f", uncorrected peak {raw}, lift at {released[-24].scan}, correction {when}"
    cue(f"{trial}/10 hold offsets {a}/{b}, lift minimum {min(f.low for f in released[-24:])}, "
        f"{before} early reports, tap peaks {peak}/{delta}, "
        f"{contacts} reported contacts{detail}")
    return clean


def score_tap(before, tap):
    early = sum(x.point is not None for x in before)
    contacts = [list(g) for active, g in groupby(tap, lambda x: x.point is not None) if active]
    clean = (not early and len(contacts) == 1
             and all(x.down and x.point != "bezel" for x in contacts[0]))
    return clean, early, len(contacts)


def window_trial(start, read, cue, long_hold):
    # Measure gaps on the scan clock. The user can react at any time after a cue.
    initial = [start.frame(read(")")) for _ in range(576 if long_hold else 24)]
    cue("Lift" if long_hold else "Again")
    clear_count = 24 if long_hold else 1
    released = wait_for(start, read, False, clear_count)
    if long_hold:
        cue("Tap the same spot once")
    lift = released[-clear_count].scan
    before = initial + released
    # A fast retap may leave no distinct lift in the sampled data.
    for _ in range(216):
        first = start.frame(read(")"))
        if first.down:
            break
        before.append(first)
    else:
        cue("Unresolved gesture, no distinct tap after lift")
        return None

    tap = [first] + wait_for(start, read, False, 24)
    contact = tap[:-24]  # Exclude the final clear scans when measuring the retap.
    if (min(map(max, start.offsets)) < THRESHOLD or not all(x.down for x in before if x.scan < lift)
            or not all(x.down for x in contact)):
        cue("Unresolved gesture, expected one hold and one tap")
        return None

    clean, early, contacts = score_tap(before, tap)
    state = start.rule.state
    when = f"closed at {start.decision}" if state == CLOSED else str(state or "pending")
    cue(f"First clear scan {lift}, tap scans {first.scan}-{contact[-1].scan}, gap {first.scan - lift}, "
        f"correction {when}, reference peak {max(x.peak for x in contact)}, "
        f"controller peak {max(x.full for x in contact)}, "
        f"early reports {early}, contacts {contacts}, {'clean' if clean else 'failed'}")
    if start.groups:
        initial, late, overflow = start.groups
        cue(f"Corrections at {state} {initial}, next scan {'over limit' if overflow else late}")
    return before, tap


def project(trial, stable, window, *, join=False):
    if trial is None:
        return None
    before, tap = trial
    rule = Recovery(20, stable=stable, window=window, join=join)

    def sample(frame):
        peak = rule.step(frame.scan, frame.samples)
        return replace(frame, point="screen" if peak >= THRESHOLD else None, delta=peak)

    prefix = [sample(f) for f in before]
    return score_tap(prefix, [sample(f) for f in tap])[0]


def compare_join(trial, start):
    """Keep the observed commit scan, including decisions driven by unrecorded channels."""
    before, tap = trial
    state = start.rule.state
    if state in (0, CLOSED):
        return None
    rule = Recovery(20, stable=STABLE_SCANS[start.tag], window=1024, join=not start.rule.join)
    measured, projected = [], []
    for f in before + tap:
        # Through the follow-up scan the reported peak is unchanged. Later peaks
        # depend on which channels joined, so only use the raw two-row samples.
        status = None
        if f.scan <= state + 1:
            status = ((state if f.scan >= state else 0) << 16) | f.full
        peak = rule.step(f.scan, f.samples, status)
        if f.scan >= tap[0].scan and f.down:
            measured.append(f.delta)
            projected.append(peak)
    peaks = max(measured), max(projected)
    return peaks[::-1] if start.rule.join else peaks


def window_trials(start, read, cue, compare):
    reference = start.means
    tag = start.tag
    trials = []
    for trial in range(1, 10):
        long_hold = trial > 6
        kind = "long" if long_hold else "quick"
        cue(f"{trial}/9 Hold the center ({kind})")
        wait_for(start, read, True, 16)
        start = Start(read(tag), reference, tag=tag)
        trial_data = window_trial(start, read, cue, long_hold)
        trials.append(trial_data)
        if compare and tag in STABLE_SCANS and trial_data:
            peaks = compare_join(trial_data, start)
            if peaks and peaks[0] != peaks[1]:
                cue(f"Trial {trial} two-row tap peak at recorded commit, without join {peaks[0]}, with join {peaks[1]}")

    def summary(results):
        return (f"{results[:6].count(True)}/6 quick, {results[6:].count(True)}/3 long clean trials, "
                f"{results.count(None)} unresolved")

    measured = [score_tap(*t)[0] if t else None for t in trials]
    lines = [f"{LABELS[tag]}window  " + summary(measured)]
    if compare:
        for stable, window, join in ((8, 512, False), (6, 512, False), (8, 1024, False),
                                     (6, 1024, False), (5, 1024, False), (6, 1024, True), (5, 1024, True)):
            results = [project(t, stable, window, join=join) for t in trials]
            extra = ", follow-up" if join else ""
            lines.append(f"two-row model  {stable} stable, {window} window{extra}  " + summary(results))
    return "\n".join(lines)


def experiment(mode, read, cue, *, model=False, compare=False):
    if mode not in MODES:
        raise ValueError("unknown held-start mode")
    if compare and not mode.endswith("-window"):
        raise ValueError("timing comparison requires a window log such as recover-window")
    op = MODES[mode]
    if op != "(" and model:
        raise ValueError("use the model with an original held-start recording")
    start = Start(read(op), tag=op, model=model)
    reference = start.means
    mode = mode.rpartition("-")[2]
    extended = mode == "idle" and op in STABLE_SCANS
    for _ in range(1025 if extended else 32):
        if start.frame(read(")")).point is not None:
            raise ValueError("reference startup was not clear")
    if extended:
        if start.decision != 1089 or start.rule.state != CLOSED:
            raise ValueError("unexpected recovery during idle search")
        cue("Idle reference stayed clear through scan 1089")
    if mode == "window":
        return window_trials(start, read, cue, compare)
    results = []
    count = 30 if extended else 10
    for trial in range(1, count + 1):
        if mode == "touch":
            cue(f"{trial}/10 Hold the center")
            wait_for(start, read, True, 16)
        start = Start(read(op), reference, tag=op, model=model)
        if mode == "touch":
            results.append(check_tap(start, read, cue, trial))
        else:
            frames = [start.frame(read(")")) for _ in range(96)]
            peak = max(f.peak for f in frames)
            reports = sum(f.point is not None for f in frames)
            results.append(peak < THRESHOLD and not reports and (not start.rule or not start.rule.state))
            cue(f"{trial}/{count} idle peak {peak}, {reports} reports")
    label = "model " if model else LABELS[op]
    return f"{label}{mode}  {sum(results)}/{count} clean trials"


def replay(path, cue=print, *, model=False, compare=False):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        mode = log.readline().strip()
        result = experiment(mode, lambda op: log.readline().strip(), cue, model=model, compare=compare)
        if log.readline().strip() != "end" or log.read(1):
            raise ValueError("missing end or extra data")
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--model", action="store_true", help="project lift recovery on the original two rows")
    parser.add_argument("--compare", action="store_true", help="compare timing rules on a window log")
    args = parser.parse_args()
    print(replay(args.path, model=args.model, compare=args.compare))
