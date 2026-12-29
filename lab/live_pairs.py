"""Experiment 130. Full-grid held starts with tracked reports and pulse decisions."""

from collections import Counter
from functools import partial

from lab import held, peak_support
from lab.centered_retaps import reference_values
from lab.coordinates import THRESHOLD
from lab.peaks import local_peaks
from lab.rise_tracking import predictions
from lab.secondary_probe import snapshot


# Fingers held through calibration and whether to interrupt recovery with
# a separate bottom tap before lifting. Include an uninterrupted control.
ROUNDS = ((1, False), (1, True), (2, False), (2, True), (2, True), (2, True))
RETURN = 384

# Experiment 136. Always start with one center finger and interrupt with
# a bottom tap. Cross spacing and lift order while keeping the cues fixed.
CLOSE_ROUNDS = (("close", "right"), ("wide", "left"), ("wide", "right"), ("close", "left"))


# Experiment 137. Return with one finger at the startup position.
GENTLE_ROUNDS = ("gently", "normally", "normally", "gently")


# Experiment 141. The label for each pair is the finger to lift first.
LIFT_ROUNDS = {
    "secondary-lifts": ("gentle", "normal", "clear"),
    "margin-lifts": ("gentle", "normal", "clear"),
    "retry-lifts": ("gentle", "tap", "bottom", "center"),
    "retry-holds": ("gentle", "normal", "normal", "gentle"),
    "secondary-lift-pairs": ("bottom", "center", "gentle"),
}


def lift_actions(trial):
    schedule = {64: "Tap bottom", 224: "Lift all"}
    if trial == "tap":
        schedule[RETURN] = "Tap center"
    elif trial == "clear":
        schedule[RETURN] = "Stay clear"
    else:
        schedule[RETURN] = "Hold normally" if trial == "normal" else "Hold gently"
        if trial in ("bottom", "center"):
            schedule.update({560: "Add bottom", 710: f"Slow lift {trial}", 865: "Lift all"})
        else:
            schedule[750] = "Slow lift center"
    return schedule


def gentle_actions(pressure, *, bottom=True):
    return {64: "Tap bottom" if bottom else "Keep holding", 224: "Lift all",
            RETURN: f"Hold {pressure}", 850: "Lift all"}


def close_actions(spacing, first):
    return {64: "Tap bottom", 224: "Lift all", RETURN: f"Hold {spacing}",
            704: f"Lift {first}", 880: "Lift all"}


def actions(fingers, bottom):
    schedule = {64: "Tap bottom" if bottom else "Keep holding", 224: "Lift all"}
    if fingers == 1:
        schedule.update({RETURN: "Tap center", 570: "Hold center", 830: "Lift all"})
    else:
        schedule.update({RETURN: "Hold both", 520: "Press left", 650: "Press right",
                         780: "Lift right", 900: "Lift left"})
    return schedule


def verify(frames, *, tag="x"):
    """Check both positions, cancellation and pulse on every captured scan."""
    rows = [frame.samples for frame in frames]
    if tag == "j":
        from lab.confirmed_retry import predictions as confirmed_predictions
        expected = list(confirmed_predictions(rows))
    elif tag == "z":
        from lab.margin_probe import predictions as margin_predictions
        expected = list(margin_predictions(rows))
    else:
        expected = list(predictions(rows, recovered_points=partial(peak_support.select, "Separate")))
    for frame, prediction in zip(frames, expected, strict=True):
        if frame.snapshot != snapshot(frame.scan, prediction):
            raise ValueError(f"tracking or pulse mismatch at scan {frame.scan}")
    return expected


def reference(read, cue, fingers, *, tag="x"):
    start = held.Start(read(tag), tag=tag)
    frames = [held.read_frame(start, read) for _ in range(32)]
    if start.rule.state or any(f.point is not None for f in frames):
        raise ValueError("reference startup was not clear")
    if fingers:
        cue("Hold center" if fingers == 1 else "Hold both")
        streak = 0
        for _ in range(3200):
            frame = held.read_frame(start, read)
            frames.append(frame)
            if frame.home:
                raise ValueError("unexpected Home during placement")
            count = sum(bool(word) for word in frame.snapshot[:2])
            streak = streak + 1 if count == fingers else 0
            if streak == 16:
                break
        else:
            raise ValueError(f"timed out waiting for {fingers} steady contacts")
    verify(frames, tag=tag)
    return start.means


def trials(read, cue, mode):
    tag = held.MODES[mode]
    # Import the model before the first reference starts filling the ring.
    if tag == "j":
        import lab.confirmed_retry
    elif tag == "z":
        import lab.margin_probe
    idle = mode in ("secondary-idle", "margin-idle", "retry-idle")
    if idle:
        rounds = [(0, 0, {})] * 2
    elif mode in ("secondary-gentle", "secondary-control"):
        bottom = mode == "secondary-gentle"
        rounds = [(1, 1, gentle_actions(p, bottom=bottom)) for p in GENTLE_ROUNDS]
    elif mode in LIFT_ROUNDS:
        rounds = [(1, 2 if t in ("bottom", "center") else 1, lift_actions(t)) for t in LIFT_ROUNDS[mode]]
    elif mode == "secondary-close":
        rounds = [(1, 2, close_actions(*trial)) for trial in CLOSE_ROUNDS]
    else:
        rounds = [(n, n, actions(n, bottom)) for n, bottom in ROUNDS]
    for number, (initial, returning, prompts) in enumerate(rounds, 1):
        means = reference(read, cue, initial, tag=tag)
        start = held.Start(read(tag), means, tag=tag)
        frames = []
        for i in range(start.rule.last_scan + 1 - start.scan):
            if i in prompts:
                cue(prompts[i])
            frame = held.read_frame(start, read)
            if idle and (frame.point is not None or max(frame.peak, frame.bezel) >= THRESHOLD
                         or (start.rule.state and frame.scan <= start.rule.last_scan)):
                raise ValueError(f"activity during idle scan {frame.scan}")
            frames.append(frame)
        expected = verify(frames, tag=tag)
        if not idle:
            counts = compare(start, frames, expected)
            if returning == 1:
                cue(f"{number}/{len(rounds)} single reports {counts['single']}/{counts['one_peak']}, "
                    f"unexpected pairs {counts['unexpected_pair']}")
            else:
                cue(f"{number}/{len(rounds)} pairs {counts['pairs']}/{counts['reference']}, "
                    f"guarded pairs {counts['guarded']}, drops to one {counts['drops']}, "
                    f"one raw peak with two corrected {counts['mixed']}")
        cue(f"{number}/{len(rounds)} minimum wait {min(f.polls for f in frames)} polls")
    return f"Verified {len(rounds)} live trials through expiry"


def compare(start, frames, expected):
    """Compare the same samples against untouched and held-start calibration."""
    counts = Counter()
    previous_pair = False
    for i in range(RETURN, len(frames)):
        frame, prediction = frames[i], expected[i]
        points = prediction.report[0]
        reference = local_peaks(reference_values(start, frame))
        if len(reference) != 2:
            if len(reference) == 1:
                counts["one_peak"] += 1
                counts["single"] += len(points) == 1
            previous_pair = False
            counts["unexpected_pair"] += len(points) == 2
            continue
        counts["reference"] += 1
        pair = len(points) == 2
        counts["drops"] += previous_pair and len(points) == 1
        previous_pair = pair
        if pair:
            counts["pairs"] += 1
            counts["guarded"] += prediction.extra
            counts["raw_pairs"] += len(local_peaks(frame.samples)) == 2
        elif len(points) == 1 and not prediction.extra and len(local_peaks(frame.samples)) == 1:
            # With one raw peak the paused controller bypasses the rise
            # checks. Count candidates only, without changing report history.
            shifts = expected[i - 1].shifts
            corrected = [v + s for v, s in zip(frame.samples, shifts, strict=True)]
            if len(local_peaks(corrected)) == 2:
                counts["mixed"] += 1
    return counts
