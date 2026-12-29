"""Run independent A4 probes, record OEM scans or inspect the scan engine."""

import argparse
import re
from pathlib import Path
import subprocess
import sys
import time

from lab import (
    boot, boundary, budget, candidate_live, combined, delivery, drift, dual, first_taps, gestures, held,
    ids, irq, multi, reader, rollover, starts, swipes, wake,
)
from lab.compact import parse_poll, summarize
from lab.paths import ROOT
from lab.reports import decode, decode_peaks
from tools.images import LINE_READS, PERIOD_READS

BUILD = ROOT / "build"
GRID_PREFIXES = {f"{tag} ".encode() for tag in held.GRID_TAGS}


def locate(name, config):
    from serial.tools import list_ports

    # Resolve by USB serial each run. macOS can reuse the same port for a different reader.
    lines = config.read_text().splitlines()
    serials = [fields[1].lower() for line in lines
               if len(fields := line.partition("#")[0].split()) == 2 and fields[0] == name]
    if len(serials) != 1:
        raise SystemExit(f"Expected one entry for {name} in {config}")
    ports = [p.device for p in list_ports.comports()
             if p.vid == 0x303a and p.pid == 0x1001 and (p.serial_number or "").lower() == serials[0]]
    if len(ports) != 1:
        raise SystemExit(f"Expected one connected {name}, found {len(ports)}")
    return ports[0]


def read_drift_reply(port):
    # pySerial's readline reads one byte at a time. Only a successful drift
    # response is guaranteed to have a full hex payload. Keep short errors fast.
    prefix = port.read(2)
    if prefix == b"/ ":
        prefix += port.read(drift.WORDS * 8)
    reply = prefix + port.readline(96)
    if not reply.endswith(b"\n"):
        raise RuntimeError("incomplete drift reply")
    return reply


def read_grid_reply(port):
    # Bulk read the fixed hex payload. A byte-at-a-time readline can miss the next slot.
    prefix = port.read(2)
    size = 71 * 9 if prefix == b") " else 0
    if prefix == b"R ":
        # Leave the newline for readline even when only 16 phases follow
        # the 144 observer words. The prefix already consumed one space.
        size = (144 + 16) * 9 - 1
    if prefix in GRID_PREFIXES:
        size = 282 * 9
    reply = prefix + port.read(size) + port.readline(256)
    if not reply.endswith(b"\n"):
        raise RuntimeError("incomplete grid reply")
    return reply


def command(port, op, *, drift_block=False, grid=False):
    # Each command character is one wire byte, including delivery codes above 127.
    port.write(op.encode("latin-1"))
    if grid:
        data = read_grid_reply(port)
    elif drift_block:
        data = read_drift_reply(port)
    else:
        data = port.readline()
    reply = data.decode("ascii").strip()
    if not reply or reply.startswith(("ERROR", "NOT_A4")):
        raise RuntimeError(f"{op} failed with {reply or 'no reply'}")
    return reply


def check(port, op, expected):
    counts = []
    for i in range(3):
        if i:
            time.sleep(0.1)
        reply = command(port, op if not i else "S")
        print(reply)
        tag, chip, signature, count, state, fault, first = reply.split()
        if tag != "S" or signature != expected or first != "01000000":
            raise RuntimeError("Unexpected program signature or reset instruction")
        counts.append(int(count, 16))
    if not counts[0] < counts[1] < counts[2]:
        raise RuntimeError("Counter did not advance")
    return counts[-1]


def capture_held(port, log, mode):
    def read(op):
        reply = command(port, held.SHORT_COMMANDS.get(op, op), grid=held.MODES[mode] in held.GRID_TAGS)
        print(reply, file=log, flush=True)
        return reply

    print("Keep the panel clear for the reference startup.", flush=True)
    print(mode, file=log, flush=True)
    result = held.experiment(mode, read, lambda message: print(message, flush=True))
    print("end", file=log, flush=True)
    print(result, flush=True)


def record_start(log, line, tag):
    print(line, file=log, flush=True)
    if line.split()[:1] != [tag]:
        raise RuntimeError(f"Expected {tag}, got {line or 'no reply'}")


def start_trial(port, log, commands, count, cues, *, held=False):
    record_start(log, command(port, chr(commands[count])), "T")
    for i in range(count):
        line = port.readline().decode("ascii").strip()
        record_start(log, line, "C")
        if i in cues:
            print(f"Action: {cues[i]}", flush=True)
    if held:
        record_start(log, port.readline().decode("ascii").strip(), "+")
    record_start(log, port.readline().decode("ascii").strip(), "END")
    return int(line.split()[1])


def capture_starts(port, log, mode, seconds, *, variant=""):
    idle = mode == "idle"
    commands = {"": starts.COMMANDS, "short": starts.SHORT_COMMANDS, "second": starts.SECOND_COMMANDS}[variant]
    short = bool(variant)
    print(f"{variant}-{mode}" if variant else mode, seconds if idle else 0, file=log, flush=True)
    if idle:
        print("Keep the panel and bezel clear.", flush=True)
    else:
        spot = "Home" if mode == "home" else "the center of the screen"
        print(f"Action: Hold {spot} now. Keep holding until told to lift.", flush=True)
        time.sleep(6)
    cues = {} if idle else starts.prompts(mode, short=short)
    for trial, count in enumerate(starts.trial_counts(mode, short), 1):
        print(f"Reset {trial}", flush=True)
        last = start_trial(port, log, commands, count, cues, held=not idle)
    if idle:
        end = last + seconds * 1_000_000
        while True:
            beat = command(port, chr(starts.WATCH))
            record_start(log, beat, "H")
            if int(beat.split()[1]) >= end:
                break
    print("DONE", file=log, flush=True)


def capture_candidate(port, log, mode):
    print(mode, file=log, flush=True)
    record_start(log, command(port, "\0"), "T")
    cues = candidate_live.CUES if mode == "touch" else {}
    if mode not in ("idle", "touch"):
        cues = swipes.prompts(mode)

    def capture(tag):
        record_start(log, port.readline().decode("ascii").strip(), tag)

    capture("H")
    for i in range(candidate_live.COUNT):
        capture("C")
        if i in cues:
            print(f"Action: {cues[i]}", flush=True)
    capture("H")
    capture("END")


def capture_first_taps(port, log, mode):
    print("Keep the screen and bezel clear until cued.", flush=True)
    print(mode, file=log, flush=True)
    cues = {} if mode == "idle" else first_taps.CUES
    for n in first_taps.SAMPLES_PER_BANK[mode]:
        commands = starts.SHORT_COMMANDS if n == 8 else starts.COMMANDS
        if mode == "second-touch":
            commands = starts.SECOND_COMMANDS
        start_trial(port, log, commands, starts.FULL, cues)
    print("DONE", file=log, flush=True)


def capture_boundary(port, log, mode):
    print("Keep the screen and bezel clear throughout.", flush=True)
    print(mode, file=log, flush=True)
    trials = boundary.schedule(mode)
    for i, trial in enumerate(trials, 1):
        print(f"Reset {i}/{len(trials)}", flush=True)
        record_start(log, command(port, trial.command), "T")
        for tag in ["C"] * boundary.REPORTS + ["B", "END"]:
            record_start(log, port.readline().decode("ascii").strip(), tag)
    print("DONE", file=log, flush=True)


def capture_delivery(port, log, mode):
    print("Keep the screen and bezel clear.", flush=True)
    start = command(port, chr(delivery.COMMANDS[mode]))
    if not start.startswith("B "):
        raise RuntimeError(f"Delivery startup failed: {start}")
    print(mode, file=log)
    print(start, file=log, flush=True)
    if mode == "touch":
        print("Touch now.", flush=True)
    # Silence is expected while idle. The bridge owns the active timeout.
    timeout = port.timeout
    try:
        port.timeout = 48 if mode == "touch" else 15
        while True:
            line = port.readline().decode("ascii").strip()
            if not line.startswith(("D ", "K ", "W ", "E ")):
                raise RuntimeError(f"Delivery stopped: {line or 'no reply'}")
            print(line, file=log, flush=True)
            if line.startswith("E "):
                break
    finally:
        port.timeout = timeout


def capture_gestures(port, log, mode):
    print("Keep the screen and bezel clear.", flush=True)
    if command(port, chr(0x1c)) != "BASELINE":
        raise RuntimeError("Gesture startup failed")
    print(mode, file=log)
    port.write(bytes([0x1a if mode == "idle" else 0x1b]))
    for index in range(gestures.COUNTS[mode]):
        line = port.readline().decode("ascii").strip()
        if not line.startswith("C "):
            raise RuntimeError(f"Gesture capture stopped after {index} scans: {line}")
        print(line, file=log)
        if index == 161 and mode == "touch":
            print("Touch now.", flush=True)
    if port.readline().strip() != b"END":
        raise RuntimeError("Missing gesture completion marker")


def capture_combined(port, log, mode):
    if command(port, chr(0x1c if mode == "idle" else 0x1f)) != "BASELINE":
        raise RuntimeError("Combined scan startup failed")
    print(mode, file=log)
    for _ in range(combined.COUNT):
        print(command(port, "R"), file=log)


def capture_multi(port, log):
    check(port, chr(0x1e), "47534c46")
    for _ in range(multi.SAMPLES):
        print(command(port, "R"), file=log)
    check(port, "S", "47534c46")


def capture_ids(port, log):
    reply = command(port, chr(0x1d))
    if reply.split()[2:4] != ["47534c45", f"{ids.PAGES * 16:08x}"]:
        raise RuntimeError(f"Finger replay did not finish cleanly: {reply}")
    for _ in range(ids.PAGES):
        print(command(port, "R"), file=log)


def capture_budget(port, log):
    print("Keep the panel and bezel clear for five seconds.", flush=True)
    check(port, ";", "47534c3f")
    # Let the timing loop finish before reading its frozen log.
    time.sleep(2.7)
    deadline = time.monotonic() + 1
    reply = command(port, "S")
    while reply.split()[2:3] == ["47534c3f"] and time.monotonic() < deadline:
        time.sleep(0.05)
        reply = command(port, "S")
    if reply.split()[2:4] != ["47534c40", "000000d7"]:
        raise RuntimeError(f"Scan budget probe did not finish cleanly: {reply}")
    lines = []
    for _ in range(144):
        line = command(port, ",")
        print(line, file=log)
        lines.append(line)
    budget.summarize(budget.parse(lines))


def capture_boot(port, log):
    print("Keep the panel and bezel clear until all 120 resets finish.", flush=True)
    trials = []
    for i, n in enumerate(boot.ORDER, 1):
        try:
            line = command(port, "*")
        except RuntimeError as exc:
            print("error", exc, file=log, flush=True)
            raise
        print(line, file=log, flush=True)
        trial = boot.parse(line, n)
        trials.append(trial)
        if not trial.clean:
            print(f"Unexpected startup report on trial {i}: {line}", flush=True)
        if i % 20 == 0:
            print(f"{i}/{len(boot.ORDER)} resets", flush=True)
    print(boot.summarize(trials))


def capture(port, log, seconds, *, independent=False):
    tag = "I" if independent else "F"
    print("Keep the panel clear for five seconds.", flush=True)
    start = time.monotonic()
    index = 0
    announced = False
    while time.monotonic() - start < seconds:
        op = "AB"[index % 2]
        frame = command(port, op)
        elapsed = time.monotonic() - start
        address = "5f80" if op == "A" else "60c0"
        if not frame.startswith(f"{tag} {address} "):
            raise RuntimeError("Unexpected scan buffer")
        print(f"{elapsed:.4f} {frame}", file=log, flush=True)
        if not announced and elapsed >= 5:
            print("Touch now. Hold for a few seconds, lift between targets, then swipe slowly.", flush=True)
            announced = True
        index += 1
        time.sleep(0.013)
    print(f"Recorded {index} buffer reads in {log.name}")


def capture_coordinates(port, log, seconds, *, peaks=False):
    print("Keep the panel clear during baseline collection.", flush=True)
    # The first report can still be the one seen in the last status read.
    signature = "47534c41" if peaks else "47534c37"
    # The peak probe reads one slot behind so its wait time is complete.
    last = check(port, '"' if peaks else ">", signature) - (2 if peaks else 1)
    start = time.monotonic()
    count = 0
    previous = None
    print("Touch now. Lift between targets and swipe slowly.", flush=True)
    while time.monotonic() - start < seconds:
        reply = command(port, "R")
        elapsed = time.monotonic() - start
        if peaks:
            sequence, _, _, point, _ = decode_peaks(reply, last)
        else:
            sequence, point, _ = decode(reply, last)
        print(f"{elapsed:.4f} {reply}", file=log, flush=True)
        if point != previous:
            print(f"{elapsed:6.2f} s  {sequence:6d}  {point or 'clear'}", flush=True)
        last, previous = sequence, point
        count += 1
    if check(port, "S", signature) <= last:
        raise RuntimeError("Controller stopped after coordinate capture")
    kind = "peak" if peaks else "coordinate"
    print(f"Verified {count} {kind} reports in {log.name}")


def capture_dual(port, log, seconds, *, fixed=False):
    inputs = dual.fixtures() if fixed else None
    signature = "47534c44" if fixed else "47534c43"
    print("Replaying fixed inputs." if fixed else "Keep clear during baseline collection.", flush=True)
    # Like the peak probe, read one completed slot behind the live report.
    last = check(port, chr(0x5c if fixed else 0x60), signature) - 2
    start = time.monotonic()
    print("Recording.", flush=True)
    while time.monotonic() - start < seconds:
        reply = command(port, "R")
        print(reply, file=log, flush=True)
        last, _, _, _ = dual.decode(reply, last, inputs)
    if check(port, "S", signature) <= last:
        raise RuntimeError("controller stopped after dual capture")


def reconnect(port, device, devices):
    import serial

    # USB can reappear on a different path. Match the registered serial again.
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        time.sleep(0.25)
        try:
            port.port = locate(device, devices)
        except SystemExit:
            continue
        try:
            port.open()
        except serial.SerialException:
            continue
        time.sleep(0.25)
        return
    raise RuntimeError("Reader did not reconnect after sleep. Reconnect USB and reset the reader.")


def capture_wake(port, log, mode, device, devices):
    print("Keep the panel clear during startup.", flush=True)
    last = check(port, wake.COMMANDS[mode], "47534c37")
    if command(port, "%") != "ARMED":
        raise RuntimeError("Light sleep did not arm")
    port.close()
    # A serial port may remain listed throughout sleep. Sending commands
    # before the batch finishes can lose them even on an open port.
    if mode == "touch":
        time.sleep(1)
        print("Touch now. Hold the center briefly, then lift. Results follow after one minute.", flush=True)
        time.sleep(61)
    else:
        time.sleep({"control": 4, "periodic": 5, "contact": 16}[mode])
    reconnect(port, device, devices)
    if command(port, "?") != "A4":
        raise RuntimeError("No A4 response after sleep")
    print(mode, file=log)
    trials = []
    for _ in range(1 if mode == "touch" else 12):
        reply = command(port, "$")
        trial = wake.parse(reply, mode, trials[-1] if trials else None)
        if trial.before < last:
            raise RuntimeError("Stale pre-sleep scan")
        print(reply, file=log, flush=True)
        trials.append(trial)
    if check(port, "S", "47534c37") <= trials[-1].poll.scan:
        raise RuntimeError("Controller stopped during wake capture")
    print(wake.summarize(mode, trials))


def capture_rollover(port, log):
    # This probe toggles between two values. The usual increasing count
    # check cannot be used here.
    status = command(port, "'").split()
    if len(status) != 7 or status[0] != "S" or status[2] != "47534c42":
        raise RuntimeError("Unexpected rollover signature")
    for _ in range(rollover.SAMPLES):
        print(command(port, "/"), file=log)


def capture_drift(port, log, seconds, *, separate=False, short=False):
    print("Keep the panel clear while collecting the baseline.", flush=True)
    if short:
        mode, op, signature = "short-bezel", "\x05", "47534c4b"
    elif separate:
        mode, op, signature = "bezel", "J", "47534c3e"
    else:
        mode, op, signature = "drift", "+", "47534c38"
    header = f"{mode} {check(port, op, signature)}"
    print(header, file=log, flush=True)
    run = drift.Run.from_header(header)
    print("Recording. For idle tests leave the panel untouched.", flush=True)
    try:
        while run.span < seconds * 1_000_000:
            reply = command(port, "/", drift_block=True)
            print(reply, file=log, flush=True)
            frames = run.add(reply)
            if run.blocks % 50 == 0 or any(f.mask for f in frames):
                print(run.summary(), flush=True)
        final = check(port, "S", signature)
        run.finish(final)
    except (RuntimeError, ValueError) as exc:
        print("error", exc, file=log, flush=True)
        raise
    print("end", final, file=log)
    print(run.summary())


def capture_reader(port, log, mode, seconds):
    print("Keep the panel clear during startup.", flush=True)
    last = check(port, "}" if mode == "missing" else "]", "47534c37")
    print(mode, file=log)
    start = time.monotonic()
    events = []
    cued = False
    while True:
        reply = command(port, "&")
        event = reader.parse(reply, events[-1] if events else None)
        if event.poll:
            if event.poll.scan < last:
                raise RuntimeError("Stale reader report")
            last = event.poll.scan
        print(reply, file=log, flush=True)
        events.append(event)
        elapsed = time.monotonic() - start
        if mode == "touch" and not cued and elapsed >= 2:
            print("Touch now. Hold, swipe, then try the bottom bezel.", flush=True)
            cued = True
        if elapsed >= seconds and (not event.active or elapsed >= seconds + 1):
            break
    if check(port, "S", "47534c37") <= last:
        raise RuntimeError("Controller stopped during reader capture")
    print(reader.summarize(mode, events))


def capture_irq(port, log, mode, seconds):
    print("Keep the panel clear during startup.", flush=True)
    signature = "5a5a5a5a" if mode == "oem" else "47534c37"
    last = check(port, irq.COMMANDS[mode], signature)
    print(mode, file=log)
    start = time.monotonic()
    cued = False
    while time.monotonic() - start < seconds:
        reply = command(port, "^")
        sample = irq.parse(reply)
        if mode != "oem" and sample.attempts:
            if sample.header < last:
                raise RuntimeError("Stale IRQ report")
            last = sample.header
        print(reply, file=log, flush=True)
        if not cued and mode in ("oem", "touch") and time.monotonic() - start >= 2:
            print("Touch now. Hold, swipe, then try the bottom bezel.", flush=True)
            cued = True
    if check(port, "S", signature) <= last:
        raise RuntimeError("Controller stopped during IRQ capture")


def capture_compact(port, log, seconds):
    print("Keep the panel clear during baseline collection.", flush=True)
    first = check(port, ">", "47534c37")
    polls = []
    print("Touch now. Lift between targets.", flush=True)
    start = time.monotonic()
    while time.monotonic() - start < seconds:
        reply = command(port, "<")
        previous = polls[-1] if polls else None
        poll = parse_poll(reply, previous)
        if poll.scan < first:
            raise RuntimeError("Report predates the status check")
        print(reply, file=log, flush=True)
        if previous is None or poll.point != previous.point:
            print(f"{time.monotonic() - start:6.2f} s  {poll.scan:6d}  {poll.point or 'clear'}", flush=True)
        polls.append(poll)
    if not polls or check(port, "S", "47534c37") <= polls[-1].scan:
        raise RuntimeError("Controller stopped during compact capture")
    print(summarize(polls))


def snapshots(port, op, tag):
    """Read a full capture between two checks of the program that produced it."""
    independent = {"I": "47534c33", "P": "47534c33", "U": "47534c34"}
    signature = independent.get(tag, "5a5a5a5a")
    before = check(port, op, signature)
    rows = []
    previous = 40  # OEM dispatch starts at frame 41.
    for i in range(16):
        reply = command(port, "R")
        if not re.fullmatch(tag + r"(?: [0-9a-f]{8}){8}", reply):
            raise RuntimeError("Invalid snapshot record")
        current = int(reply.split()[1], 16)
        if tag in independent:
            if current != (i + 1) * 65536:
                raise RuntimeError("Unexpected sampler heartbeat")
        elif current <= previous:
            raise RuntimeError("Live frame numbers did not advance")
        previous = current
        rows.append(reply)
        print(reply)
    after = check(port, "S", signature)
    if after <= max(before, previous):
        raise RuntimeError("Counter did not advance past the capture")
    return rows


def trace_record(port, tag, count=6):
    reply = command(port, "R")
    if len(reply) != 1 + 9 * count or not re.fullmatch(tag + r"(?: [0-9a-f]{8})+", reply):
        raise RuntimeError("Invalid startup record")
    return reply, tuple(int(field, 16) for field in reply.split()[1:])


def read_trace(port, op, tag, phases):
    """Read the six-word startup records, checking the probe and phase markers."""
    before = check(port, op, "5a5a5a5a")
    rows = []
    samples = []
    previous = 0
    print("  phase+row index    changes  frame    words A  words B")
    for number, phase in enumerate(phases, 1):
        reply, (marker, index, total, frame, a, b) = trace_record(port, tag)
        if marker != ((phase << 8) | number):
            raise RuntimeError("Unexpected startup phase or record number")
        if index > 0xffff or max(a, b) > 80:
            raise RuntimeError("Invalid startup index or buffer count")
        polls = 1 if tag != "J" and number == 9 else 8192
        if not 0 <= total - previous <= polls:
            raise RuntimeError("Invalid scan index change count")
        previous = total
        samples.append((index, total, frame, a, b))
        rows.append(reply)
        print(reply)
    if check(port, "S", "5a5a5a5a") <= before:
        raise RuntimeError("OEM counter stalled after startup")
    return rows, samples


def trace_startup(port, order):
    """Compare scan progress with the OEM frame counter around the two final stores."""
    op, middle = {"mask-first": ("D", 1), "control-first": ("E", 2)}[order]
    rows, samples = read_trace(port, op, "J", [0] * 4 + [middle] * 8 + [3] * 4)
    print("Between writes (decimal)")
    print("Observed index changes", samples[11][1] - samples[3][1])
    print("OEM frame counter advance", samples[11][2] - samples[3][2])
    return rows


def trace_visibility(port, mode):
    """Compare consecutive buffer counts with the OEM frame handler still masked."""
    op = {"nop": "N", "asi2": "V"}[mode]
    rows, samples = read_trace(port, op, op, [0] * 8 + [4] * 8)
    print("Words different from AAAAAAAA (decimal)")
    for label, (index, total, frame, a, b) in zip(("Before", "After"), samples[7:9]):
        print(f"{label:6}  A {a:2}  B {b:2}  index {index}  changes {total}  frame {frame}")
    if any(row[2] for row in samples[:12]):
        raise RuntimeError("OEM frame counter active during masked comparison")
    if samples[8][1] != samples[7][1]:
        print("The scan index changed between the two counts. Repeat with a new log.")
    return rows


def record_index(marker, number, last_index, *, timeout=False):
    index, end = (marker >> 8) & 255, marker & 255
    if marker >> 16 != number or index > 3 or end != index:
        raise RuntimeError("Invalid record or scan index changed during read")
    if timeout:
        if last_index is not None and index != last_index:
            raise RuntimeError("Index changed during reported timeout")
    elif last_index is not None and index != (last_index + 1) % 4:
        raise RuntimeError("Nonconsecutive scan indices")
    return index


def scan_index(marker, frame, number, last_index, *, sampled=True):
    index = record_index(marker, number, last_index)
    if sampled and frame:
        raise RuntimeError("OEM frame counter active during masked capture")
    if not sampled and frame != 0xffffffff:
        raise RuntimeError("Missing sentinel for unsampled frame counter")
    return index


DATA_WORDS = 75
COUNTER_READS = {"frame": "1", "skip": "2", "shift": "3"}
INDEPENDENT = {
    "idle": "0", "basic": "-", "mask": "K", "start": "9",
    "seq0": ":", "seq7": "=", "seq14": "_", "seq15": "~", "seq16": "@",
}
EVICTION = {"control": "4", "lines": "5", "repeat": "6", "fixed-only": "7", "lines-only": "8"}


def read_word_map(port, op):
    """Compare each word to the same buffer on the preceding scan."""
    independent = op in INDEPENDENT.values()
    signature = "47534c35" if independent else "5a5a5a5a"
    before = check(port, op, signature)
    rows = []
    previous = None
    last_index = None
    changes = []
    for number in range(1, 6):
        reply, words = trace_record(port, op, 4 + 2 * DATA_WORDS)
        marker, state, sum_a, sum_b = words[:4]
        if independent:
            # Remaining poll budget replaces the OEM frame field. Zero means timeout.
            if state > 65536:
                raise RuntimeError("Invalid poll budget")
            index = record_index(marker, number, last_index, timeout=state == 0)
        else:
            sampled = op in ("Y", "Z") or number in (1, 5)
            index = scan_index(marker, state, number, last_index, sampled=sampled)
        buffers = words[4:4 + DATA_WORDS], words[4 + DATA_WORDS:]
        if tuple(sum(bank) & 0xffffffff for bank in buffers) != (sum_a, sum_b):
            raise RuntimeError("Word map checksum mismatch")
        if independent or (number == 1 and op in EVICTION.values()):
            a, b = [sum(word != 0xaaaaaaaa for word in bank) for bank in buffers]
            if independent:
                result = f"change after {65537 - state} polls" if state else "timeout"
                print(f"Record {number}  index {index}  {result}  words different from fill  A {a}  B {b}")
            else:
                print(f"First record, words different from AAAAAAAA (out of {DATA_WORDS})  A {a}  B {b}")
        if previous is not None:
            # Keep the changed bits so we can distinguish both channels in each word.
            maps = [{i: a ^ b for i, (a, b) in enumerate(zip(old, new)) if a != b}
                    for old, new in zip(previous, buffers)]
            changes.append((last_index, index, maps))
        previous = buffers
        last_index = index
        rows.append(reply)
    if check(port, "S", signature) <= before:
        raise RuntimeError("Counter stalled after word map capture")
    return rows, changes


def channel_indices(changes, count):
    """Each 32-bit XOR holds the changes in two consecutive channels."""
    return {i for i in range(count) if changes.get(i // 2, 0) & (0xffff << (16 * (i % 2)))}


def changed_channels(changes):
    """Count the 140 screen channels and the bottom sensor in the OEM layout."""
    return len(channel_indices(changes, 141))


def trace_word_map(port, mode):
    op = {"once": "Y", "each": "Z", **COUNTER_READS, **EVICTION, **INDEPENDENT}[mode]
    rows, changes = read_word_map(port, op)
    print("Buffer  words 0 through 74 (# changed, . unchanged)")
    varying = set()
    for last_index, index, maps in changes:
        selected = "A" if index & 1 else "B"
        if last_index == index:
            print(f"Index {index} unchanged")
        else:
            print(f"Index {last_index} -> {index} selects {selected}")
        for name, positions in zip("AB", maps):
            marks = "".join("#" if i in positions else "." for i in range(DATA_WORDS))
            print(f"{name}  {len(positions):2}   {marks}")
        if mode in INDEPENDENT:
            a, b = [channel_indices(bank, 2 * DATA_WORDS) for bank in maps]
            varying.update(a, b)
            print(f"Changed channels (0-149)  A {len(a)}  B {len(b)}")
        elif mode in EVICTION:
            a, b = [len({i // 8 for i in positions}) for positions in maps]
            print(f"Lines with changes (out of 10)  A {a}  B {b}")
            print(f"Changed channels (0-140)  A {changed_channels(maps[0])}  B {changed_channels(maps[1])}")
    if mode in INDEPENDENT:
        print(f"Varying positions 0-139  {len(varying.intersection(range(140)))}/140"
              f"  position 140  {int(140 in varying)}/1  positions 141-149  {len(varying.difference(range(141)))}/9")
        print(f"Varying channels across both buffers ({len(varying)})")
        print("".join("#" if i in varying else "." for i in range(2 * DATA_WORDS)))
    return rows


def trace_sweep(port, order, reads):
    """Start a fresh scan for each fixed load and compare all four transitions."""
    rows = []
    summary = []
    for tag in (reads if order == "forward" else reversed(reads)):
        address = reads[tag]
        print(f"Testing read at 0x{address:04x}")
        records, changes = read_word_map(port, tag)
        rows.extend(records)
        for before, after, maps in changes:
            a, b = [",".join(map(str, sorted(positions))) or "-" for positions in maps]
            summary.append(f"{address:04x}    {before} -> {after}   {a:<24}  {b}")
    print("Read    Index    A changed words           B changed words")
    print(*summary, sep="\n")
    return rows


def trace_freshness(port, mode):
    """Track changes in both buffers over 16 consecutive scan indices."""
    op = {"once": "W", "each": "X"}[mode]
    before = check(port, op, "5a5a5a5a")
    rows = []
    previous = None
    last_index = None
    first_changes = [0, 0]
    sum_changes = [0, 0]
    print("  row+idx  frame    first A  first B  sum A    sum B")
    for number in range(1, 17):
        reply, (marker, frame, a, b, sum_a, sum_b) = trace_record(port, op)
        index = scan_index(marker, frame, number, last_index)
        last_index = index
        # The OEM lookup selects A on odd indices and B on even ones.
        first, sums = (a, b), (sum_a, sum_b)
        if previous is not None:
            last_first, last_sums = previous
            selected = 0 if index & 1 else 1
            for column, buffer in enumerate((selected, 1 - selected)):
                first_changes[column] += first[buffer] != last_first[buffer]
                sum_changes[column] += sums[buffer] != last_sums[buffer]
        previous = first, sums
        rows.append(reply)
        print(reply)
    if check(port, "S", "5a5a5a5a") <= before:
        raise RuntimeError("OEM counter stalled after freshness capture")
    print("Changes in 15 transitions (selected buffer, other buffer)")
    print("First word", *first_changes)
    print("75-word sum", *sum_changes)
    return rows


def verify_setup(rows):
    """Check the complete words, including the bits outside the dimension fields."""
    if len(rows) != 16:
        raise RuntimeError("Expected 16 setup records")
    readings = [[int(word, 16) for word in row.split()[3:]] for row in rows]
    baseline = readings[0]
    if readings[-1] != baseline:
        raise RuntimeError("Setup did not restore the six original register words")
    expected = [(baseline[0] & ~0x1f) | 5, (baseline[1] & ~0x7ff) | 75] + [0x5f80, 0x60c0] * 2
    if baseline == expected:
        raise RuntimeError("All six words already matched, so setup is inconclusive")
    for i, words in enumerate(readings[1:-1], start=2):
        if words != expected:
            raise RuntimeError(f"Unexpected setup readback in record {i}")
    indices = sorted({int(row.split()[2], 16) for row in rows})
    print(f"Verified 14 readbacks and restoration of all six words. Observed scan indices {indices}")


def live_scan(port, position):
    return snapshots(port, "F" if position == "first" else "L", "L")


def compare_registers(port):
    initial = snapshots(port, "I", "I")
    live = snapshots(port, "G", "G")
    post = snapshots(port, "T", "P")
    addresses = ("FF050048", "FF050004", "FF050040", "FF080008", "FF080054", "FF08007C", "FF080080")
    print("Register  Before OEM -> Live -> After restart (hexadecimal)")
    for field, address in enumerate(addresses, start=2):
        values = [", ".join(dict.fromkeys(row.split()[field] for row in rows))
                  for rows in (initial, live, post)]
        print(address, " -> ".join(values), sep="  ")
    return initial + live + post


def handoff(port, log):
    # The bridge checks the OEM counter before replacing the first two pages.
    time.sleep(0.5)
    reply = command(port, "H")
    print(reply)
    status = reply.split()
    if len(status) != 7 or status[0] != "S" or status[2] != "47534c32" or status[6] != "01000000":
        raise RuntimeError("Unexpected monitor signature or reset instruction")

    print("elapsed  signature B4       B8       address slots (4 words)            index    A[0:2]   B[0:2]")
    start = time.monotonic()
    previous = None
    for i in range(24):
        if i:
            time.sleep(0.1)
        reply = command(port, "M")
        fields = reply.split()
        if (len(fields) != 11 or fields[:2] != ["M", "47534c32"] or
                any(not re.fullmatch("[0-9a-f]{8}", word) for word in fields[2:])):
            raise RuntimeError("Invalid monitor record")
        heartbeat = int(fields[2], 16)
        if previous is not None and heartbeat <= previous:
            raise RuntimeError("Monitor heartbeat stalled")
        previous = heartbeat
        line = f"{time.monotonic() - start:.4f} {reply}"
        print(line, file=log, flush=True)
        print(line)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", choices=["a4", "a4lite"])
    parser.add_argument("log", type=Path, nargs="?", help="omit for the independent counter only")
    parser.add_argument("--devices", type=Path, default=Path.home() / ".config/gslx680-lab/devices")
    mode = parser.add_mutually_exclusive_group()
    parser.add_argument("--seconds", type=int, help="idle watch after multi-start (default 120) "
                        "or OEM, IRQ or reader duration (default 90)")
    mode.add_argument("--wake", choices=wake.COMMANDS, help="read the first report after light sleep")
    mode.add_argument("--reader", choices=("idle", "touch", "missing"), help="read on rising edges with release recovery")
    mode.add_argument("--irq", choices=irq.COMMANDS, help="record GPIO9 edges alongside eight-byte reports")
    mode.add_argument("--rollover", action="store_true", help="compare single and confirmed B4 reads across a carry")
    mode.add_argument("--short-bezel", type=int, metavar="SECONDS",
                      help="log screen and bezel with a fixed eight-sample baseline per bank")
    mode.add_argument("--bezel", type=int, metavar="SECONDS", help="log independent bezel and screen signals")
    mode.add_argument("--drift", type=int, metavar="SECONDS", help="track every scan against a fixed baseline")
    mode.add_argument("--compact", type=int, metavar="SECONDS", help="time the eight-byte coordinate report")
    mode.add_argument("--multi-start", choices=("idle", "home", "center"),
                      help="check the combined program after controller resets")
    mode.add_argument("--short-start", choices=("idle", "home", "center"),
                      help="repeat the startup checks with eight samples per bank")
    mode.add_argument("--second-start", choices=("idle", "home", "center"),
                      help="check resets using the second-lowest of eight readings per bank")
    mode.add_argument("--boundary", choices=boundary.MODES,
                      help="add timed taps to an untouched electrode across calibration")
    mode.add_argument("--first-taps", choices=tuple(first_taps.SAMPLES_PER_BANK),
                      help="test first and edge taps after clear starts")
    mode.add_argument("--delivery", choices=delivery.COMMANDS, help="read multi-touch reports on GPIO9")
    mode.add_argument("--gestures", choices=gestures.COUNTS, help="record consecutive live multi-touch scans")
    mode.add_argument("--candidate", choices=("idle", "touch", *swipes.SERIES),
                      help="check the live reader candidate")
    mode.add_argument("--combined", choices=("idle", "replay"), help="time consecutive complete scans and IRQs")
    mode.add_argument("--multi", action="store_true", help="verify 24-byte multi-touch reports across updates")
    mode.add_argument("--ids", action="store_true", help="verify controller IDs on recorded and synthetic points")
    mode.add_argument("--dual", type=int, metavar="SECONDS", help="verify two live screen coordinates")
    mode.add_argument("--dual-replay", type=int, metavar="SECONDS", help="verify two coordinates on fixed inputs")
    mode.add_argument("--peaks", type=int, metavar="SECONDS", help="verify live screen peak detection")
    mode.add_argument("--coordinates", type=int, metavar="SECONDS", help="verify on-controller coordinates")
    mode.add_argument("--touch", type=int, metavar="SECONDS", help="record independent scans without an OEM backup")
    mode.add_argument("--held-start", choices=tuple(held.MODES),
                      help="test held starts and lift recovery against an untouched reference")
    mode.add_argument("--budget", action="store_true", help="measure spare scan time on a clear panel")
    mode.add_argument("--boot", action="store_true", help="time 30 controller resets per baseline length")
    mode.add_argument("--independent", choices=INDEPENDENT, help="compare scan settings without OEM code")
    mode.add_argument("--eviction", choices=EVICTION,
                      help="compare fixed and conflicting reads with ASI 2 writes or without them (-only)")
    mode.add_argument("--period-sweep", choices=["forward", "reverse"],
                      help="test reads from 0x0000 through 0x0f00 in 256-byte steps")
    mode.add_argument("--line-sweep", choices=["forward", "reverse"],
                      help="test each aligned word from 0x04fc through 0x0520")
    mode.add_argument("--counter-read", choices=COUNTER_READS,
                      help="before each buffer pass, read 0x500, skip the read or read 0x520")
    mode.add_argument("--word-map", choices=["once", "each"], help="show which scan buffer words change")
    mode.add_argument("--freshness", choices=["once", "each"], help="write through ASI 2 once or before every read")
    mode.add_argument("--visibility", choices=["nop", "asi2"], help="compare buffer counts with interrupts masked")
    mode.add_argument("--startup", choices=["mask-first", "control-first"],
                      help="separate the last two OEM startup writes")
    mode.add_argument("--setup", action="store_true", help="set, read back and restore scan dimensions and slots")
    mode.add_argument("--live", choices=["first", "last"], help="sample the scan engine during OEM processing")
    mode.add_argument("--registers", action="store_true", help="compare live and restarted scan registers")
    mode.add_argument("--handoff", action="store_true", help="replace OEM processing with the SPARC monitor")
    args = parser.parse_args()
    diagnostic = (args.held_start or args.budget or args.boot or args.setup or args.live or args.registers or args.startup
                  or args.visibility or args.freshness or args.word_map or args.counter_read or args.line_sweep or args.period_sweep
                  or args.eviction or args.independent)
    drift_seconds = (args.drift, args.bezel, args.short_bezel)
    durations = (args.touch, args.coordinates, args.peaks, args.dual, args.dual_replay, args.compact, *drift_seconds)
    streaming = (args.candidate or args.boundary or args.first_taps or args.delivery or args.gestures or args.combined
                 or args.multi or args.ids or args.rollover or args.wake is not None or any(n is not None for n in durations))
    startup = args.second_start or args.short_start or args.multi_start
    timed = startup == "idle" or args.irq is not None or args.reader is not None
    if args.seconds is not None and not timed and (diagnostic or args.handoff or streaming or startup):
        parser.error("--seconds only applies to OEM scans, --irq, --reader and idle startup checks")
    if args.seconds is None:
        args.seconds = 120 if startup else 90
    streaming = streaming or startup or args.irq is not None or args.reader is not None
    if (diagnostic or args.handoff or streaming) and not args.log:
        parser.error("this experiment requires an output log")
    if any(n is not None and n < 6 for n in (args.seconds, *durations)):
        parser.error("allow at least six seconds")
    import serial
    from esptool.reset import HardReset

    if args.candidate:
        candidate_live.check_build(BUILD)
    device = locate(args.device, args.devices)
    if args.log and args.log.exists():
        parser.error(f"{args.log} already exists")
    subprocess.run([sys.executable, "-m", "esptool", "--chip", "esp32s3", "-p", device,
                    "--no-stub", "load-ram", BUILD / "gsl_probe.bin"], check=True)
    time.sleep(0.8)
    with serial.Serial(device, 115200, timeout=5) as port:
        try:
            if command(port, "?") != "A4":
                raise RuntimeError("No A4 response")
            print("   ID       B0       B4       B8       BC       RAM[0]")
            check(port, "C", "47534c31")
            if args.held_start:
                with args.log.open("x") as log:
                    capture_held(port, log, args.held_start)
            elif startup:
                with args.log.open("x") as log:
                    variant = "second" if args.second_start else "short" if args.short_start else ""
                    capture_starts(port, log, startup, args.seconds, variant=variant)
                print(starts.replay(args.log))
            elif args.boundary:
                with args.log.open("x") as log:
                    capture_boundary(port, log, args.boundary)
                print(boundary.replay(args.log))
            elif args.first_taps:
                with args.log.open("x") as log:
                    capture_first_taps(port, log, args.first_taps)
                print(first_taps.replay(args.log))
            elif args.delivery:
                with args.log.open("x") as log:
                    capture_delivery(port, log, args.delivery)
                print(delivery.replay(args.log))
            elif args.gestures:
                with args.log.open("x") as log:
                    capture_gestures(port, log, args.gestures)
                print(gestures.summary(gestures.load(args.log)))
            elif args.candidate:
                with args.log.open("x") as log:
                    for style in swipes.SERIES.get(args.candidate, (args.candidate,)):
                        capture_candidate(port, log, style)
                replay = swipes.replay if args.candidate in swipes.SERIES else candidate_live.replay
                print(replay(args.log))
            elif args.combined:
                with args.log.open("x") as log:
                    capture_combined(port, log, args.combined)
                print(combined.replay(args.log))
            elif args.multi:
                with args.log.open("x") as log:
                    capture_multi(port, log)
                print(multi.replay(args.log))
            elif args.ids:
                with args.log.open("x") as log:
                    capture_ids(port, log)
                ids.replay(args.log)
            elif args.budget:
                with args.log.open("x") as log:
                    capture_budget(port, log)
            elif args.boot:
                with args.log.open("x") as log:
                    capture_boot(port, log)
            elif args.wake:
                with args.log.open("x") as log:
                    capture_wake(port, log, args.wake, args.device, args.devices)
            elif args.reader:
                with args.log.open("x") as log:
                    capture_reader(port, log, args.reader, args.seconds)
            elif args.irq:
                with args.log.open("x") as log:
                    capture_irq(port, log, args.irq, args.seconds)
                print(irq.summarize(*irq.load(args.log)))
            elif args.rollover:
                with args.log.open("x") as log:
                    capture_rollover(port, log)
                print(rollover.replay(args.log))
            elif any(drift_seconds):
                with args.log.open("x") as log:
                    capture_drift(port, log, args.drift or args.bezel or args.short_bezel,
                                  separate=args.bezel is not None, short=args.short_bezel is not None)
            elif args.compact is not None:
                with args.log.open("x") as log:
                    capture_compact(port, log, args.compact)
            elif args.dual is not None or args.dual_replay is not None:
                with args.log.open("x") as log:
                    capture_dual(port, log, args.dual or args.dual_replay, fixed=args.dual_replay is not None)
                print(dual.summary(dual.replay(args.log)))
            elif args.coordinates is not None or args.peaks is not None:
                with args.log.open("x") as log:
                    capture_coordinates(port, log, args.coordinates or args.peaks, peaks=args.peaks is not None)
            elif args.touch is not None:
                check(port, "!", "47534c36")
                with args.log.open("x") as log:
                    capture(port, log, args.touch, independent=True)
                check(port, "S", "47534c36")
            elif diagnostic:
                if args.independent:
                    rows = trace_word_map(port, args.independent)
                elif args.line_sweep:
                    rows = trace_sweep(port, args.line_sweep, LINE_READS)
                elif args.period_sweep:
                    rows = trace_sweep(port, args.period_sweep, PERIOD_READS)
                elif args.word_map or args.counter_read or args.eviction:
                    rows = trace_word_map(port, args.word_map or args.counter_read or args.eviction)
                elif args.freshness:
                    rows = trace_freshness(port, args.freshness)
                elif args.visibility:
                    rows = trace_visibility(port, args.visibility)
                elif args.startup:
                    rows = trace_startup(port, args.startup)
                elif args.setup:
                    rows = snapshots(port, "U", "U")
                elif args.registers:
                    rows = compare_registers(port)
                else:
                    rows = live_scan(port, args.live)
                with args.log.open("x") as log:
                    print(*rows, sep="\n", file=log)
                if args.setup:
                    verify_setup(rows)
            elif args.log:
                check(port, "O", "5a5a5a5a")
                with args.log.open("x") as log:
                    if args.handoff:
                        handoff(port, log)
                    else:
                        capture(port, log, args.seconds)
        finally:
            try:
                if port.is_open and (args.held_start or args.budget or args.boot or args.independent or streaming):
                    command(port, "Q")  # hold the touch controller in reset before rebooting the reader
            finally:
                if port.is_open:
                    HardReset(port, uses_usb=True)()


if __name__ == "__main__":
    run()
