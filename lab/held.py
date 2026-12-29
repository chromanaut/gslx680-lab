"""Compare reports with sensor readings relative to an untouched startup."""

import argparse
from dataclasses import dataclass, replace
import gzip
from itertools import groupby
from pathlib import Path
import re
import struct
from statistics import median

from lab.coordinates import PITCH, THRESHOLD, centroid
from lab.drift import HOME_FLAG
from lab.home import BOTTOM_ROW, HomeButton, weak_edge
from lab.neighborhood import support
from lab.recovery import CLOSED, Recovery
from lab.reports import unpack_point


# Printable tags already select other probes on the wire.
MARGIN_TAGS = ("y", "z", "q", "k", "j")
GRID_TAGS = ("g", "d", "t", "u", "v", "w", "x", *MARGIN_TAGS)
SHORT_COMMANDS = {"j": "\x0aR", "z": "\x0aM", "x": "\x0aS", "d": "\x0aL",
                  "g": "\x0d", "n": "\x04", "8": "\x06", "S": "\x08"}
MODES = {
    "idle": "(", "touch": "(",
    "recover-idle": "{", "recover-touch": "{", "recover-window": "{",
    "combined-idle": "P", "combined-touch": "P", "combined-edge": "P", "combined-center": "P",
    "short-idle": "8", "short-retaps": "8",
    "second-idle": "S", "second-retaps": "S",
    "follow-idle": "n", "follow-touch": "n", "follow-retaps": "n", "follow-lifts": "n",
    "single-replay": "u", "rise-replay": "v", "secondary-replay": "w", "margin-replay": "y",
    "snapshot-replay": "q", "retry-replay": "k",
    "retry-swipes": "j", "retry-holdout": "j", "retry-paced": "j", "retry-right": "j",
    "retry-delivery": "j", "retry-weak": "j", "retry-taps": "j",
    "retry-idle": "j", "retry-lifts": "j", "retry-holds": "j",
    "margin-idle": "z", "margin-lifts": "z",
    "secondary-idle": "x", "secondary-pairs": "x", "secondary-close": "x", "secondary-gentle": "x",
    "secondary-control": "x", "secondary-lifts": "x", "secondary-lift-pairs": "x",
    "grid-idle": "g", "grid-lifts": "g", "grid-onsets": "g",
    "distant-idle": "d", "distant-lifts": "d", "distant-movement": "d", "distant-replay": "t",
    "follow-pairs": "n", "follow-second-lifts": "n",
    "neighborhood-idle": "n", "neighborhood-touch": "n",
    "five-idle": ".", "five-window": ".",
    "join-idle": "#", "join-window": "#",
    "six-idle": "|", "six-touch": "|", "six-window": "|",
}
LABELS = {
    "n": "neighborhood ", "(": "", "{": "recovery ", "|": "six-scan recovery ",
    "P": "combined recovery ", "8": "short baseline ", "S": "second-lowest ",
    "#": "join recovery ", ".": "five-scan recovery ",
}
STABLE_SCANS = {"|": 6, "#": 6, ".": 5, "P": 5, "8": 5, "S": 5, "n": 5, "g": 5}


@dataclass(frozen=True)
class Frame:
    scan: int
    point: tuple[int, int] | str | None
    peak: int   # strongest center channel relative to the untouched reference
    delta: int  # strongest recorded channel after correction
    low: int    # most negative original difference in the recorded channels
    raw: int    # peak before correction
    samples: tuple[int, ...]  # original differences for timing projections
    full: int | None          # controller peak over the entire array, when recorded
    bezel: int = 0            # channel 140 relative to the untouched reference
    home: bool = False        # reported flag in the combined format
    screen_peak: int | None = None  # corrected screen peak, excluding the bezel
    polls: int | None = None  # completed wait iterations before the next scan
    snapshot: tuple[int, ...] = ()  # assigned ID positions, published header and pulse
    retry: int | None = None  # live decision and attempts used

    @property
    def down(self):
        return self.peak >= THRESHOLD


def lift_groups(trace, *, separate=False, paused_margin=False):
    if not re.fullmatch(r"\d+ \d+( [0-9a-f]{8}){1,12}", trace):
        raise ValueError("invalid correction trace")
    first, total, *words = trace.split()
    first, total = int(first), int(total)
    overflow = total == 13
    pairs = [divmod(int(word, 16), 65536) for word in words]
    minimum = 1 if separate and pairs[0][0] == 140 else 2
    # A sole strong leader is stored before the second pass over weaker
    # neighbors. Only those neighbors may be out of order with the leader.
    low, high = (162, 1518) if paused_margin else (116, 1472)
    weak = paused_margin and any(amount < low for _, amount in pairs[:first])
    ordered = pairs[1:first] if weak else pairs[:first]
    lower, upper = (98, 161) if weak else (low, high)
    if (not minimum <= first <= len(pairs) or len(pairs) != (first if overflow else total)
            or len(dict(pairs)) != len(pairs)
            or any(channel > (139 if paused_margin else 140) for channel, _ in pairs)
            or any(not low <= amount <= high for _, amount in pairs[:1] + pairs[first:])
            or any(not lower <= amount <= upper for _, amount in pairs[1:first])
            or sorted(ordered) != ordered or sorted(pairs[first:]) != pairs[first:]):
        raise ValueError("invalid correction groups")
    return dict(pairs[:first]), dict(pairs[first:]), overflow


class Start:
    def __init__(self, reply, reference=None, *, tag="(", model=False, first=None):
        self.tag = tag
        self.tracked = tag in ("w", "x", *MARGIN_TAGS)
        self.rise = tag == "v" or self.tracked
        self.single = tag == "u" or self.rise
        self.distant = tag in ("d", "t")
        self.timed = self.distant or self.single
        short = tag in SHORT_COMMANDS or self.timed
        self.separate = tag == "P" or short
        samples = 8 if short else 32
        self.scan = self.heartbeat = 2 * samples
        self.width = 140 if tag in GRID_TAGS else 40 if tag == "n" else 20
        if first is None:
            first = 70 - self.width // 2
        elif tag != "n" or first not in range(0, 101, 10):
            raise ValueError("invalid four-row band")
        self.channels = tuple(range(first, first + self.width))
        if self.separate:
            self.channels += (140,)
        count = len(self.channels)
        self.recover = tag != "("
        self.model = model
        self.rule = None
        self.groups = None
        if tag in ("k", "j"):
            from lab.confirmed_retry import Confirmed
            self.rule = Confirmed()
        elif tag in MARGIN_TAGS:
            from lab.retap_deficit import Correction
            self.rule = Correction(18)
        elif self.single:
            from lab.single_recovery import Single
            self.rule = Single(self.channels, self.scan)
        elif self.distant:
            from lab.distant_recovery import Distant
            self.rule = Distant(self.channels, self.scan)
        elif tag in STABLE_SCANS:
            self.rule = Recovery(count, stable=STABLE_SCANS[tag], window=1024, join=tag in ("#", ".") or self.separate,
                                 bezel=self.width if self.separate else None, baseline=self.scan)
        elif self.recover or model:
            self.rule = Recovery(20)
        if not reply.startswith(tag) or not re.fullmatch(rf" [0-3]( [0-9a-f]{{8}}){{{2 * count}}}", reply[1:]):
            raise ValueError("invalid startup sums")
        _, index, *words = reply.split()
        self.index = int(index)
        sums = [int(word, 16) for word in words]
        if max(sums) > samples * 65535:
            raise ValueError("invalid baseline sum")
        # The second-lowest program stores the selected reading times eight.
        if tag in ("S", "n", *GRID_TAGS) and any(value % samples for value in sums):
            raise ValueError("invalid scaled second-lowest reading")
        means = [(value + samples // 2) // samples for value in sums]
        self.means = (means[:count], means[count:])
        self.offsets = [[a - b for a, b in zip(current, clean)]
                        for current, clean in zip(self.means, reference or self.means)]
        self.decision = None

    def frame(self, reply):
        reply, marker, trace = reply.partition(" + ")
        size = 1 + self.width // 2 + self.recover + self.separate + self.timed
        if self.tracked:
            size += 4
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
        polls = 65536 - int(words.pop(0), 16) if self.timed else None
        if self.timed and (not 0 < polls < 65536 or live <= scan):
            raise ValueError("incomplete scan timing")
        snapshot = ()
        if self.tracked:
            snapshot = tuple(int(w, 16) for w in words[-4:])
            words = words[:-4]
        data = struct.pack(f"<{len(words)}I", *(int(w, 16) for w in words))
        delta = struct.unpack(f"<{len(words) * 2}h", data)
        peak = max(d + offset for d, offset in zip(delta[:self.width], self.offsets[bank]))
        bezel = 0
        home = False
        screen = None
        point = int(point, 16)
        retry = None
        if self.separate:
            if self.tag == "j":
                retry = delta[-1]
            elif delta[-1]:
                raise ValueError("invalid bezel padding")
            delta = delta[:-1]
            bezel = delta[-1] + self.offsets[bank][-1]
            corrected = delta[-1] + self.rule.shift[-1]
            home = bool(point & HOME_FLAG)
            point &= ~HOME_FLAG
            screen = status & 0xffff
            if home != (corrected >= THRESHOLD) or bool(point) != (screen >= THRESHOLD):
                raise ValueError("independent report disagrees with corrected peaks")
            levels = [d + s for d, s in zip(delta[:self.width], self.rule.shift)]
            if self.single and self.rule.paused:
                # Only an extra point uses resumed corrections. Check whether
                # it should exist independently below, after the group trace.
                raw = delta[:self.width]
                if not (self.rise and point and max(raw) < THRESHOLD):
                    levels = raw
            if self.tag in GRID_TAGS:
                if screen != max(0, max(levels)):
                    raise ValueError("full grid disagrees with screen peak")
                if point and unpack_point(point) != centroid(levels, levels.index(screen)):
                    raise ValueError("full grid disagrees with screen coordinates")
            elif screen < max(levels):
                raise ValueError("screen peak below recorded channels")
            # Recovery closes on either region. The slot stores the screen peak only.
            status = (status & 0xffff0000) | max(screen, corrected)
        report = unpack_point(point)
        if home and report is None:
            report = "bezel"
        if max(delta) >= THRESHOLD and report is None:
            raise ValueError("missing report above running threshold")
        follow = self.rule is not None and self.rule.join and scan == self.rule.state + 1
        if bool(marker) != follow:
            raise ValueError("missing or unexpected correction trace")
        overflow = False
        if follow:
            margin = self.tag in MARGIN_TAGS and self.rule.paused
            initial, late, overflow = lift_groups(trace, separate=self.separate, paused_margin=margin)
            if (late or overflow) and (report is not None or scan > self.rule.last_scan):
                raise ValueError("late correction after contact or expiry")
            if self.rule.shift != [initial.get(c, 0) for c in self.channels]:
                raise ValueError("initial corrections disagree with recorded channels")
            self.groups = initial, late, overflow
        if self.timed:
            # All channels are present. Never feed the device decision back into the model.
            if self.single:
                expected = self.rule.report(scan, delta)
                if retry is not None and retry != self.rule.trace_word:
                    raise ValueError(f"retry decision or attempt count disagrees at scan {scan}")
                visible = expected.screen if self.rise else expected.ordinary
                if (bool(point), home) != (visible, expected.home):
                    raise ValueError(f"single-history report disagrees at scan {scan}")
                effective = max(max(levels), corrected)
            else:
                effective = self.rule.step(scan, delta)
            if follow and self.rule.overflow != overflow:
                raise ValueError("full-grid follow-up overflow disagrees with trace")
            if self.rule.state != status >> 16:
                raise ValueError(f"full-grid recovery disagrees at scan {scan}")
        else:
            effective = self.rule.step(scan, delta, status, overflow=overflow) if self.rule else max(delta)
        if follow:
            combined = initial | late
            if self.rule.shift != [combined.get(c, 0) for c in self.channels]:
                raise ValueError("late corrections disagree with recorded channels")
        if self.rule and self.rule.state and self.decision is None:
            self.decision = scan
        if self.recover and ((status & 0xffff) >= THRESHOLD) != (report is not None):
            raise ValueError("controller peak and report disagree")
        if self.model:
            # Project detection only. The unrecorded rows preclude a full centroid.
            report = "screen" if effective >= THRESHOLD else None
        return Frame(scan, report, peak, effective, min(delta), max(delta), delta,
                     status & 0xffff if self.recover else None, bezel, home, screen, polls, snapshot, retry)


class _LogReader:
    def __init__(self, log, starts):
        self.log = log
        self.starts = starts

    def __call__(self, op):
        return self.log.readline().strip()


def read_frame(start, read):
    """Decode one scan and retain it only for callers requesting a verified recording."""
    frame = start.frame(read(")"))
    if isinstance(read, _LogReader) and read.starts is not None:
        # A selected reference can have no scans. Record a start only
        # when its first frame arrives, including scans between cues.
        if not read.starts or read.starts[-1][0] is not start:
            read.starts.append((start, []))
        read.starts[-1][1].append(frame)
    return frame


def wait_for(start, read, down, count):
    frames = []
    streak = 0
    for _ in range(3200):
        f = read_frame(start, read)
        frames.append(f)
        streak = streak + 1 if f.down == down else 0
        if streak == count:
            return frames
    raise ValueError(f"timed out waiting for {'contact' if down else 'release'}")


def check_tap(start, read, cue, trial):
    held = [read_frame(start, read) for _ in range(24)]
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
             and all(x.down and not x.home and x.point != "bezel" for x in contacts[0]))
    return clean, early, len(contacts)


def combined_releases(frames):
    """Replay Home on the independent reports, including the held-start interval."""
    button = HomeButton()
    releases = []
    for frame in frames:
        point = frame.point if isinstance(frame.point, tuple) else None
        event = button.update(frame.scan, point, frame.home)
        if event is not None:
            releases.append(event)
    return releases


def compare_edge(frames, cue):
    # Preserve the original reports for scoring. Only simulate the Home decision.
    projected = []
    removed = 0
    for f in frames:
        if weak_edge(f.point, f.home, f.screen_peak):
            f = replace(f, point="bezel")
            removed += 1
        projected.append(f)
    events = combined_releases(projected)
    cancelled = sum(r.cancelled for r in events)
    cue(f"Edge model  {removed} points suppressed, {len(events) - cancelled} Home, {cancelled} cancelled")


def placement_trial(start, read, cue, compare):
    cue("Recording. Hold Home, boundary, then display. Lift between holds and repeat the sequence once.")
    frames = [read_frame(start, read) for _ in range(3328)]
    if frames[-1].point is not None:
        raise ValueError("recording ended during a hold")
    for active, group in groupby(frames, lambda f: f.point is not None):
        if not active:
            continue
        rows = list(group)
        both = [f.screen_peak for f in rows if f.home and isinstance(f.point, tuple)]
        detail = f", screen peaks during overlap {min(both)}–{max(both)}" if both else ""
        cue(f"{rows[0].scan}–{rows[-1].scan}  {sum(f.home for f in rows)} bezel, "
            f"{sum(isinstance(f.point, tuple) for f in rows)} screen, {len(both)} both{detail}")
    releases = combined_releases(frames)
    cancelled = sum(r.cancelled for r in releases)
    if compare:
        compare_edge(frames, cue)
    return f"combined edge  {len(releases) - cancelled} Home, {cancelled} cancelled"


def return_peaks(overlap, shifts, on_home):
    """Peak of the returning finger in the recorded channels before and after correction."""
    channels = (20,) if on_home else range(20)
    peaks = {i: max(f.samples[i] for f in overlap) for i in channels}
    return max(peaks.values()), max(value + shifts[i] for i, value in peaks.items())


def combined_trials(start, read, cue, *, center_only, compare):
    """Drive the cues from the untouched reference, even when a report is missing."""
    reference = start.means

    def wait(message, center, home):
        cue("Action: " + message)
        frames = []
        streak = 0
        for _ in range(1600):
            f = read_frame(start, read)
            frames.append(f)
            observed = f.down, f.bezel >= THRESHOLD
            streak = streak + 1 if observed == (center, home) else 0
            if streak == 24:
                return frames
        raise ValueError(f"timed out waiting for {message}")

    passed = 0
    trials = (False,) if center_only else (True, False)
    for on_home in trials:
        held, other = ("Home", "the center") if on_home else ("the center", "Home")
        wait(f"Hold {held} through startup", not on_home, on_home)
        start = Start(read("P"), reference, tag="P")
        initial = [read_frame(start, read) for _ in range(24)]
        if not all((f.down, f.bezel >= THRESHOLD) == (not on_home, on_home) for f in initial):
            raise ValueError("hold did not span startup")
        before = initial + wait("Lift", False, False)
        phases = [
            wait(f"Hold {other}", on_home, not on_home),
            wait(f"Keep holding. Add a finger on {held}", True, True),
            wait(f"Lift only the finger on {held}", on_home, not on_home),
            wait("Lift both", False, False),
        ]
        frames = [f for phase in phases for f in phase]

        # Each phase must appear once, with no loss of the first contact.
        def regions(f):
            return isinstance(f.point, tuple), f.home

        sequence = [state for state, _ in groupby(before + frames, regions)]
        clear, single = (False, False), (on_home, not on_home)
        expected = [clear, single, (True, True), single, clear]
        shifts = start.rule.shift
        recovered = bool(shifts[-1]) if on_home else any(shifts[:-1])
        settled = all(regions(phase[-1]) == target for phase, target in zip(phases, expected[1:]))
        clean = recovered and settled and all(f.point is None for f in before) and sequence == expected
        releases = combined_releases(before + frames)
        action = len(releases) == 1 and not releases[0].cancelled
        overlap = [f for f in frames if regions(f) == (True, True)]
        if clean:
            # A reported contact freezes the shifts before the second finger arrives.
            raw, corrected = return_peaks(overlap, shifts, on_home)
            cue(f"Return peak {raw} before correction, {corrected} after")
        edge = [f.screen_peak for f in overlap if f.point[1] >= BOTTOM_ROW]
        if edge:
            cue(f"Bottom row during bezel hold, {len(edge)} scans, screen peaks {min(edge)}–{max(edge)}")
        if len(releases) == 1:
            decision = "Home" if action else "Home cancelled"
            cue(f"{decision} at scan {releases[0].scan}")
        else:
            cue(f"Expected one bezel release, got {len(releases)}")
        if compare:
            compare_edge(before + frames, cue)
        clean = clean and action
        passed += clean
        cue(f"Startup on {held}, correction {start.rule.state}, "
            f"shifts {start.groups[0] | start.groups[1] if start.groups else {}}, "
            f"both {len(overlap)} scans, "
            f"{'clean' if clean else 'failed'}")
    return f"combined recovery touch  {passed}/{len(trials)} clean trials"


def describe_retap(before, tap, cue):
    """Distinguish a missing tap from a point outside the two recorded rows' timing."""
    early = [x for x in before if x.point is not None]
    if early:
        bottom = sum(isinstance(x.point, tuple) and x.point[1] >= BOTTOM_ROW for x in early)
        cue(f"Before retap, first point {early[0].point} at scan {early[0].scan}, "
            f"{bottom}/{len(early)} reports on bottom row")
    points = [x for x in tap if isinstance(x.point, tuple)]
    if points:
        outside = [x for x in points if not x.down]
        cue(f"Screen scans {points[0].scan}-{points[-1].scan}, "
            f"{len(points) - len(outside)} within reference, {len(outside)} outside")
        if outside:
            x = outside[0]
            cue(f"Outside reference at scan {x.scan}, point {x.point}, "
                f"{'four' if len(x.samples) == 41 else 'two'} rows {x.peak}, screen {x.screen_peak}")


def window_trial(start, read, cue, long_hold):
    # Measure gaps on the scan clock. The user can react at any time after a cue.
    initial = [read_frame(start, read) for _ in range(576 if long_hold else 24)]
    cue("Lift" if long_hold else "Again")
    clear_count = 24 if long_hold else 1
    released = wait_for(start, read, False, clear_count)
    if long_hold:
        cue("Tap the same spot once")
    lift = released[-clear_count].scan
    before = initial + released
    # A fast retap may leave no distinct lift in the sampled data.
    waiting = []
    for _ in range(216):
        first = read_frame(start, read)
        if first.down:
            break
        waiting.append(first)
    else:
        if start.tag in SHORT_COMMANDS:
            describe_retap(before, waiting, cue)
        cue("Unresolved gesture, no distinct tap after lift")
        return None

    before.extend(waiting)
    tap = [first] + wait_for(start, read, False, 24)
    contact = tap[:-24]  # Exclude the final clear scans when measuring the retap.
    if (min(max(bank[:start.width]) for bank in start.offsets) < THRESHOLD
            or not all(x.down for x in before if x.scan < lift)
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
    if start.tag in SHORT_COMMANDS:
        describe_retap(before, tap, cue)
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


def band_start(ys):
    # Sensor rows run bottom to top. Round the start of a four-row
    # band centered on the median y to the nearest row.
    y = median(ys)
    return 10 * max(0, min(10, 12 - int((y + PITCH / 2) // PITCH)))


def select_band(start, read):
    # Screen coordinates cover every row, even outside the four recorded rows.
    ys = []
    for _ in range(3200):
        frame = read_frame(start, read)
        if frame.home:
            raise ValueError("unexpected Home during placement")
        if not isinstance(frame.point, tuple):
            ys.clear()
            continue
        ys.append(frame.point[1])
        if len(ys) == 16:
            return band_start(ys)
    raise ValueError("timed out waiting for a steady screen hold")


def selected_start(line, phase, first, reference=None):
    prefix = f"{phase} {first} "
    if first not in range(0, 101, 10) or not line.startswith(prefix):
        raise ValueError("unexpected row selection")
    return Start(line[len(prefix):], reference, tag="n", first=first)


def follow_start(clear, first, read):
    reference = selected_start(read("\x0b" + chr(ord("A") + first // 10)), "r", first)
    # All overlapping channels, including Home, must still match the
    # untouched startup. The two banks remain distinct across resets.
    if reference.index != clear.index:
        raise ValueError("reference bank index changed")
    for old, new in zip(clear.means, reference.means, strict=True):
        original = dict(zip(clear.channels, old, strict=True))
        if any(original[c] != value for c, value in zip(reference.channels, new, strict=True)
               if c in original):
            raise ValueError("reference calibration changed")
    return selected_start(read("\x0c"), "f", first, reference.means)


def clear_start(read, tag="n"):
    start = Start(read(tag), tag=tag)
    for _ in range(32):
        if read_frame(start, read).point is not None or start.rule.state:
            raise ValueError("reference startup was not clear")
    return start


def follow_idle(read, cue):
    passed = 0
    for first in range(0, 101, 10):
        start = follow_start(clear_start(read), first, read)
        frames = [read_frame(start, read) for _ in range(96)]
        peak = max(max(f.peak, f.bezel) for f in frames)
        clean = peak < THRESHOLD and not start.rule.state and not any(f.point for f in frames)
        passed += clean
        cue(f"Channels {first}–{first + 39}, peak {peak}, {'clear' if clean else 'check recording'}")
    return f"follow idle  {passed}/11 clear bands"


LIFT_TRIALS = 8
HOLD_SCANS = 80
AFTER_LIFT = 288


def follow_lifts(read, cue):
    """Keep recording after the lift cue, including any apparent returns."""
    for trial in range(1, LIFT_TRIALS + 1):
        reference = clear_start(read)
        cue(f"{trial}/{LIFT_TRIALS} Hold center")
        first = select_band(reference, read)
        start = follow_start(reference, first, read)
        for _ in range(HOLD_SCANS):
            read_frame(start, read)
        cue("Lift")
        for _ in range(AFTER_LIFT):
            read_frame(start, read)
    return f"Recorded {LIFT_TRIALS} lifts, {AFTER_LIFT} scans per trial after the cue"


# Reverse the order within alternating pairs to spread out practice effects.
SECOND_CONTACT = (False, True, True, False) * 2
BEFORE_SECOND = 64
SECOND_WINDOW = 208
SECOND_LIFTS = 6
GRID_RETAPS = (False, True, True, False, False, True)
GRID_TAP_DELAY = 192
# Three alternating control/bottom pairs, then two lift-only controls.
ONSET_TRIALS = tuple((second, i < 6) for i, second in enumerate(SECOND_CONTACT))


# Repeat in reverse order so each cue has one early and one late trial.
MOVEMENT_CUES = ("Stay still", "Press a little firmer", "Slide down two millimeters")
MOVEMENT_CUES += MOVEMENT_CUES[::-1]


def grid_trials(read, cue, mode):
    """Capture the entire grid through expiry, even if a touch returns."""
    tag = MODES[mode]
    idle = mode.endswith("-idle")
    if idle:
        schedule = ((None, False),) * 2
    elif mode == "grid-onsets":
        schedule = [("Tap bottom" if second else "Keep holding", retap)
                    for second, retap in ONSET_TRIALS]
    elif mode == "distant-movement":
        schedule = [(action, True) for action in MOVEMENT_CUES]
    else:
        schedule = [("Tap bottom", retap) for retap in GRID_RETAPS]
    for trial, (action, retap) in enumerate(schedule, 1):
        clear = clear_start(read, tag)
        if not idle:
            cue(f"{trial}/{len(schedule)} Hold center")
            select_band(clear, read)  # Same 16 consecutive screen reports as the four-row test.
        start = Start(read(tag), clear.means, tag=tag)
        waits = []
        for i in range(start.rule.last_scan + 1 - start.scan):
            if not idle:
                if i == BEFORE_SECOND:
                    cue(action)
                if i == BEFORE_SECOND + SECOND_WINDOW:
                    cue("Lift")
                if retap and i == BEFORE_SECOND + SECOND_WINDOW + GRID_TAP_DELAY:
                    cue("Tap center gently" if mode == "grid-onsets" else "Tap center")
            frame = read_frame(start, read)
            if frame.polls is not None:
                waits.append(frame.polls)
            if idle and (frame.point is not None or max(frame.peak, frame.bezel) >= THRESHOLD
                         or (start.rule.state and frame.scan <= start.rule.last_scan)):
                raise ValueError(f"activity during idle scan {frame.scan}")
        if waits:
            cue(f"{trial}/{len(schedule)} minimum wait {min(waits)} polls")
        if idle:
            cue(f"{trial}/{len(schedule)} grid clear through scan {start.scan}")
    return f"Recorded {len(schedule)} full-grid trials through expiry"


def second_start(read, cue, trial, total, second):
    reference = clear_start(read)
    cue(f"{trial}/{total} Hold center")
    first = select_band(reference, read)
    start = follow_start(reference, first, read)
    for _ in range(BEFORE_SECOND):
        read_frame(start, read)
    cue("Tap bottom" if second else "Keep holding")
    for _ in range(SECOND_WINDOW):
        read_frame(start, read)
    cue("Lift")
    return start


def follow_second_lifts(read, cue):
    """Capture through the first scan past the deadline, regardless of reports."""
    for trial in range(1, SECOND_LIFTS + 1):
        start = second_start(read, cue, trial, SECOND_LIFTS, True)
        while start.scan <= start.rule.last_scan:
            read_frame(start, read)
    return f"Recorded {SECOND_LIFTS} lifts after bottom contact"


def follow_pairs(read, cue):
    """Use the untouched center reference even when a screen report is missed."""
    for trial, second in enumerate(SECOND_CONTACT, 1):
        start = second_start(read, cue, trial, len(SECOND_CONTACT), second)
        wait_for(start, read, False, 24)
        cue("Tap center")
        for _ in range(288):
            if read_frame(start, read).down:
                wait_for(start, read, False, 24)
                break
        else:
            cue("No center return in the reference")
    return f"Recorded {len(SECOND_CONTACT)} paired-start trials"


def follow_retaps(read, cue):
    """Center each short retap independently, with a fresh untouched reference."""
    clean = 0
    for trial in range(1, 9):
        reference = clear_start(read)
        cue(f"{trial}/8 Hold center")
        first = select_band(reference, read)
        start = follow_start(reference, first, read)
        cue(f"Recording channels {first}–{first + 39}")
        result = window_trial(start, read, cue, False)
        if result and score_tap(*result)[0]:
            clean += 1
    return f"follow retaps  {clean}/8 clean retaps"


def neighborhood_trials(start, read, cue, *, follow=False):
    reference = start.means
    retaps = holds = 0
    for trial, place in enumerate(("same spot", "slightly left", "slightly right") * 2, 1):
        if follow:
            if trial > 1:
                start = clear_start(read)
            location = ("middle", "upper", "lower")[(trial - 1) % 3]
            cue(f"{trial}/6 Hold {location}")
            first = select_band(start, read)
            start = follow_start(start, first, read)
            cue(f"Recording channels {first}–{first + 39}")
        else:
            cue(f"{trial}/6 Hold center")
            wait_for(start, read, True, 16)
            start = Start(read("n"), reference, tag="n")
        result = window_trial(start, read, cue, False)
        if result and score_tap(*result)[0]:
            retaps += 1
        cue(f"Gentle hold, {place}")
        frames = [read_frame(start, read) for _ in range(216)]
        cue("Lift")
        frames.extend(wait_for(start, read, False, 24))
        active = [f for f in frames if f.down]
        points = [f for f in frames if isinstance(f.point, tuple)]
        uninterrupted = bool(active and active[-1].scan - active[0].scan + 1 == len(active))
        clean = uninterrupted and points == active and not any(f.home for f in frames)
        holds += clean
        cue(f"Hold {trial}: {len(active)} reference scans, {len(points)} screen points, "
            f"peak {max(f.peak for f in frames)}, {'complete' if clean else 'check timing'}")
        cue(support(start, frames))
    label = "follow" if follow else "neighborhood"
    return f"{label} touch  {retaps}/6 clean retaps, {holds}/6 complete holds"


def window_trials(start, read, cue, compare):
    reference = start.means
    tag = start.tag
    trials = []
    total = 10 if tag in SHORT_COMMANDS else 9
    for trial in range(1, total + 1):
        long_hold = trial > 6
        kind = "long" if long_hold else "quick"
        cue(f"{trial}/{total} Hold the center ({kind})")
        hold = wait_for(start, read, True, 16)
        if tag in SHORT_COMMANDS:
            # These scans still use the preceding calibration. A clean
            # retap can hide a weak or split response to the next hold.
            span = hold[-16:]
            points = [isinstance(f.point, tuple) for f in span]
            runs = sum(active for active, _ in groupby(points))
            cue(f"Before reset {trial}, scans {span[0].scan}-{span[-1].scan}, "
                f"screen {sum(points)}/16, runs {runs}, Home {sum(f.home for f in span)}")
        start = Start(read(tag), reference, tag=tag)
        trial_data = window_trial(start, read, cue, long_hold)
        trials.append(trial_data)
        if compare and tag in STABLE_SCANS and trial_data:
            peaks = compare_join(trial_data, start)
            if peaks and peaks[0] != peaks[1]:
                cue(f"Trial {trial} two-row tap peak at recorded commit, without join {peaks[0]}, with join {peaks[1]}")

    def summary(results):
        return (f"{results[:6].count(True)}/6 quick, {results[6:].count(True)}/{total - 6} long clean trials, "
                f"{results.count(None)} unresolved")

    measured = [score_tap(*t)[0] if t else None for t in trials]
    name = "retaps" if tag in SHORT_COMMANDS else "window"
    lines = [f"{LABELS[tag]}{name}  " + summary(measured)]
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
    if compare and not mode.endswith("-window") and mode not in ("combined-touch", "combined-center", "combined-edge"):
        raise ValueError("comparison requires a window log such as recover-window or a combined gesture log")
    op = MODES[mode]
    if op != "(" and model:
        raise ValueError("use the model with an original held-start recording")
    if mode in ("retry-swipes", "retry-holdout", "retry-paced", "retry-right",
                "retry-delivery", "retry-weak", "retry-taps"):
        from lab.swipe_grid import trials
        return trials(read, cue, mode)
    if op == "k":
        from lab.confirmed_retry import trials
        return trials(read, cue)
    if op == "q":
        from lab.snapshot_timing import trials
        return trials(read, cue)
    if op in ("x", "z", "j"):
        from lab.live_pairs import trials
        return trials(read, cue, mode)
    if op in ("w", "y"):
        from lab.secondary_probe import timing_trials
        return timing_trials(read, cue, margin=op == "y")
    if op in ("t", "u", "v"):
        from lab.distant_probe import fixed_trials
        if op in ("u", "v"):
            # Import before starting the controller. Loading the reference
            # model after the first scan can exhaust the eight-slot ring.
            import lab.single_recovery
            if op == "v":
                from lab.rise_probe import trials
                return fixed_trials(read, cue, fixtures=trials, tag=op, first="k")
            from lab.single_probe import trials
            return fixed_trials(read, cue, fixtures=trials, tag=op, first="a")
        return fixed_trials(read, cue)
    if op in GRID_TAGS:
        return grid_trials(read, cue, mode)
    if mode == "follow-idle":
        return follow_idle(read, cue)
    if mode == "follow-lifts":
        return follow_lifts(read, cue)
    if mode == "follow-second-lifts":
        return follow_second_lifts(read, cue)
    if mode == "follow-pairs":
        return follow_pairs(read, cue)
    if mode == "follow-retaps":
        return follow_retaps(read, cue)
    if mode == "follow-touch":
        return neighborhood_trials(clear_start(read), read, cue, follow=True)
    start = Start(read(op), tag=op, model=model)
    reference = start.means
    mode = mode.rpartition("-")[2]
    extended = mode == "idle" and op in STABLE_SCANS
    for _ in range(1025 if extended else 32):
        if read_frame(start, read).point is not None:
            raise ValueError("reference startup was not clear")
    if extended:
        if start.decision != start.rule.last_scan + 1 or start.rule.state != CLOSED:
            raise ValueError("unexpected recovery during idle search")
        cue(f"Idle reference stayed clear through scan {start.decision}")
    if op == "n" and mode == "touch":
        return neighborhood_trials(start, read, cue)
    if mode == "edge":
        return placement_trial(start, read, cue, compare)
    if op == "P" and mode in ("touch", "center"):
        return combined_trials(start, read, cue, center_only=mode == "center", compare=compare)
    if mode in ("window", "retaps"):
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
            frames = [read_frame(start, read) for _ in range(96)]
            peak = max(f.peak for f in frames)
            if start.separate:
                peak = max(peak, max(f.bezel for f in frames))
            reports = sum(f.point is not None for f in frames)
            results.append(peak < THRESHOLD and not reports and (not start.rule or not start.rule.state))
            cue(f"{trial}/{count} idle peak {peak}, {reports} reports")
    label = "model " if model else LABELS[op]
    return f"{label}{mode}  {sum(results)}/{count} clean trials"


def replay(path, cue=print, *, model=False, compare=False, starts=None, expected=None):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "rt", encoding="ascii") as log:
        mode = log.readline().strip()
        if expected is not None and mode != expected:
            raise ValueError(f"expected a {expected} recording")
        read = _LogReader(log, [] if starts is not None else None)
        result = experiment(mode, read, cue, model=model, compare=compare)
        if log.readline().strip() != "end" or log.read(1):
            raise ValueError("missing end or extra data")
        if starts is not None:
            starts.extend(read.starts)
        return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument("--model", action="store_true", help="project lift recovery on the original two rows")
    parser.add_argument("--compare", action="store_true", help="compare timing rules or simulate the combined bezel edge filter")
    args = parser.parse_args()
    print(replay(args.path, model=args.model, compare=args.compare))
