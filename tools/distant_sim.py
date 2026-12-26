"""Optional QEMU verification of recovery, finger IDs and GPIO decisions."""

from functools import partial
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from lab import baseline, distant_probe, multi, peak_support, rise_probe, rise_tracking, single_probe
from lab.coordinates import THRESHOLD
from lab.paths import ROOT
from tools import boundary_sim


def assemble(out, *, count=1025, names=("distant", "distant_replay", "single_replay", "rise_replay", "rise")):
    # Load both fake scan buffers after calibration. The live image sees
    # the same 0xaaaa seed as the boundary simulator, plus each signed delta.
    source = (ROOT / "firmware/boundary_sim.inc").read_text()
    fill = """
    subcc %l1, BASELINE_SCANS, %o0
    bl buffers_ready
    sethi %hi(0x200000), %o1
    umul %o0, 284, %o0
    add %o1, %o0, %o1
    mov 284, %o2
copy_input:
    sub %o2, 4, %o2
    ld [%o1 + %o2], %o3
    st %o3, [%l4 + %o2]
    cmp %o2, 0
    bne copy_input
    st %o3, [%l5 + %o2]
buffers_ready:
"""
    source = source.replace("BASELINE_SCANS + 24", f"BASELINE_SCANS + {count}")
    # Fixed inputs replace both buffers. Omit the unused copy loop so
    # the instrumented secondary program still fits below address 0x1000.
    if not all(name.endswith("_replay") for name in names):
        source = source.replace("fake_index:", "fake_index:" + fill)
    if "margin_replay" in names:
        # The real image ends four bytes before its table. Only the QEMU
        # copy needs extra space for register and report instrumentation.
        fixed = (ROOT / "firmware/fixed_input.inc").read_text()
        (out / "fixed_input.inc").write_text(fixed.replace("0x1000", "0x200000"))
    (out / "boundary_sim.inc").write_text(source)
    boundary_sim.assemble(out, names=names)


def verify(out, name, rows, *, program="distant"):
    # Even channels occupy the low half of each big-endian SPARC word.
    retry = program in ("confirmed_retry", "retry_replay", "retry_live")
    wait = retry or program == "approach_wait"
    active_stride = 292 if retry else {"snapshot_support": 284, "approach_wait": 288}.get(program, 0)
    snapshot = bool(active_stride) or program in ("snapshot_probe", "snapshot_replay")
    timed = program in ("retry_replay", "retry_live", "snapshot_replay", "secondary_replay",
                        "secondary_live", "margin_replay", "margin_live")
    fixed_snapshots = snapshot and program.endswith("_replay")
    if program.endswith("_replay"):
        base = {"margin_replay": 0x200000, "snapshot_replay": 0x3600}.get(program, 0x1000)
        table = rows
        if retry:
            from lab.confirmed_retry import expand

            base = 0x3600
            table = rows[:2] + rows[16:17] + rows[25:36]
            if len(table) != 14 or expand(table) != tuple(rows):
                raise ValueError("wrong retry input schedule")
        if program == "snapshot_replay":
            table = rows[:14]
            if len(table) != 14 or any(row != table[-1] for row in rows[14:]):
                raise ValueError("snapshot replay must repeat grid 14 after the fixed table")
        raw = b"".join(struct.pack("<142h", *row, 0) for row in table)
        if not timed:
            rows = rows + (rows[-1],) * (1025 - len(rows))
    else:
        base = 0x200000
        raw = b"".join(struct.pack("<142H", *(0xaaaa + x for x in row), 0) for row in rows)
    code = (out / f"{program}.text").read_bytes()
    if len(code) > base:
        raise ValueError("simulator code overlaps fixed inputs")
    inputs = b"".join(struct.pack(">I", word) for (word,) in struct.iter_unpack("<I", raw))
    image = code.ljust(base, b"\0") + inputs
    if snapshot:
        if len(code) > 0x2000:
            raise ValueError("snapshot program overlaps the peak grid")
        # Stale contents at reset, including a sentinel between metadata and grids.
        image = image[:0x2800] + b"\xa5" * 576 + image[0x2a40:]
    if program == "snapshot_replay":
        # Run one extra scan to finish the last poll count and test the stop.
        stop = 16 + len(rows) - 1
        image = image[:0x280c] + struct.pack(">I", stop) + b"\xa5" * (0x2b00 - 0x2810) + image[0x2b00:]
    (out / "sim.bin").write_bytes(image)
    capture_shifts = (snapshot and not fixed_snapshots) or program in (
        "rise", "secondary", "secondary_live", "margin", "margin_live")
    records = boundary_sim.record(out, 17, len(rows), name, shifts=True, history=capture_shifts,
                                  slots=timed or snapshot, snapshots=snapshot, fixed_snapshots=fixed_snapshots,
                                  active_stride=active_stride)
    if snapshot:
        trace = None
        if active_stride:
            from lab.snapshot_support import spans

            trace = verify_support(out, name, rows, wait=wait, retry=retry, live=program == "retry_live")
            if any(trace):
                print(name, *((outcome.name, start, end) for outcome, start, end in spans(trace)))
        verify_snapshots(out, name, rows, fixed=program == "snapshot_replay", decisions=trace)
        if fixed_snapshots and (out / "snapshot_table").read_bytes() != inputs:
            raise ValueError(f"{name}: fixed snapshot inputs overwritten")
    history = (out / "history").read_bytes() if capture_shifts else None
    if retry:
        from lab.confirmed_retry import predictions

        expected = list(predictions(rows))
    elif wait:
        from lab.approach_wait import predictions

        expected = list(predictions(rows))
    elif snapshot or program in ("margin", "margin_replay", "margin_live"):
        from lab.margin_probe import predictions

        expected = list(predictions(rows))
    elif program == "secondary" or timed:
        expected = list(rise_tracking.predictions(rows, recovered_points=partial(peak_support.select, "Separate")))
    else:
        expected = list(rise_tracking.predictions(rows, program))
    for scan, (frame, words) in enumerate(zip(expected, records, strict=True), 17):
        if (multi.decode(words[:6]) != (scan, frame.report)
                or words[6:] != (frame.status, frame.pulse)):
            raise ValueError(f"{name} scan {scan}: report, status or GPIO mismatch {words} vs "
                             f"{frame.report, frame.status, frame.pulse}")
        if history is not None and struct.unpack_from(">141I", history, (scan - 17) * 564) != frame.shifts:
            raise ValueError(f"{name} scan {scan}: correction mismatch")
    if timed or snapshot:
        from lab.secondary_probe import snapshot as slot_words

        # Only the last eight reports survive in the verification ring.
        slots = (out / "slots").read_bytes()
        for scan, frame in enumerate(expected[-8:], 17 + max(0, len(expected) - 8)):
            offset = (scan & 7) * 320
            if snapshot:
                row = rows[scan - 17]
                if struct.unpack_from(">140h", slots, offset + 12) != tuple(row[c ^ 1] for c in range(140)):
                    raise ValueError(f"{name} scan {scan}: raw ring grid mismatch")
            if (struct.unpack_from(">I", slots, offset)[0] != scan
                    or (timed and struct.unpack_from(">4I", slots, offset + 304) != slot_words(scan, frame))):
                raise ValueError(f"{name} scan {scan}: verification slot mismatch")
    if (out / "shifts").read_bytes() != struct.pack(">141I", *expected[-1].shifts):
        raise ValueError(f"{name}: final correction mismatch")
    print(name, len(rows), "scans matched")
    return expected


def verify_support(out, name, rows, *, wait=False, retry=False, live=False):
    from lab.approach_wait import Wait
    from lab.snapshot_support import observations

    if retry:
        from lab.confirmed_retry import Confirmed, observations

        model, stride = Confirmed(), 292
    else:
        model, stride = (Wait(), 288) if wait else (None, 284)
    data = (out / "active").read_bytes()
    slots = (out / "slots").read_bytes() if live else None
    trace = []
    for i, (decision, anchor, held) in enumerate(observations(rows, model=model)):
        trace.append(decision)
        if live and i >= len(rows) - 8:
            word = struct.unpack_from(">Hh", slots, ((i + 17) & 7) * 320 + 292)
            if word != (model.trace_word, rows[i][140]):
                raise ValueError(f"{name} scan {i+17}: retry decision or Home sample mismatch")
        if retry and struct.unpack_from(">I", data, stride * i + 288)[0] != model.uses:
            raise ValueError(f"{name} scan {i+17}: retry counter mismatch")
        if wait:
            age = -1 if model.reference.active else model.age
            actual = struct.unpack_from(">i", data, stride * i + 284)[0]
            if actual != age:
                raise ValueError(f"{name} scan {i+17}: wait state {actual} vs {age}")
        if struct.unpack_from(">I", data, stride * i + 280)[0] != held:
            raise ValueError(f"{name} scan {i+17}: active reference hold mismatch")
        if anchor is not None and struct.unpack_from(">140h", data, stride * i) != tuple(
                anchor[c ^ 1] for c in range(140)):
            raise ValueError(f"{name} scan {i+17}: active reference grid mismatch")
    return trace


def verify_snapshots(out, name, rows, *, fixed=False, decisions=None):
    from lab.snapshot_probe import states

    data = (out / "snapshots").read_bytes()
    sentinel = 0xa5a5a5a5
    if fixed:
        if data[-576:] != data[-1152:-576]:
            raise ValueError(f"{name}: snapshot changed after stop")
        rows = rows[:-1]
        sentinel = 16 + len(rows)
        trace = b"".join(struct.pack(">i", phase) for phase, *_ in states(rows))
        if (out / "phases").read_bytes() != trace + b"\xa5" * 4:
            raise ValueError(f"{name}: snapshot phase trace mismatch")
    for i, (phase, offset, count, grids) in enumerate(states(rows)):
        header = struct.unpack_from(">iIII", data, i * 576)
        expected_header = phase, offset, count, sentinel if decisions is None else decisions[i]
        if header != expected_header:
            raise ValueError(f"{name} scan {i+17}: snapshot {header} vs {expected_header}")
        for slot, grid in enumerate(grids):
            start = i * 576 + 16 + slot * 280
            expected = b"\xa5" * 280 if grid is None else struct.pack(
                ">140h", *(grid[c ^ 1] for c in range(140)))
            if data[start:start + 280] != expected:
                raise ValueError(f"{name} scan {i+17}: snapshot {slot} grid mismatch")


def snapshots():
    from lab.snapshot_probe import cases, recordings, timing_cases

    with TemporaryDirectory() as tmp:
        check = partial(check_live, tmp, "snapshot_probe")
        fixed = [len(check(name, rows)) for name, rows in cases()]
        print(len(fixed), "snapshot cases,", sum(fixed), "scans")
        # Include one further scan to check that readback stays stable.
        banks = [len(check_live(tmp, "snapshot_replay", name, rows + (rows[-1],)))
                 for name, rows in timing_cases()]
        print(len(banks), "fixed banks,", sum(banks), "scans")
        trials = [len(check(name, rows)) for name, rows in recordings()]
        print(len(trials), "recordings,", sum(trials), "scans")


def snapshot_support(*, wait=False, retry=False):
    from lab.snapshot_probe import recordings
    if retry:
        from lab.confirmed_retry import cases, timing_cases
    elif wait:
        from lab.approach_wait import cases
    else:
        from lab.snapshot_support import cases

    with TemporaryDirectory() as tmp:
        if retry:
            banks = [len(check_live(tmp, "retry_replay", name, rows)) for name, rows in timing_cases()]
            print(len(banks), "fixed banks", sum(banks), "scans")
        program = "confirmed_retry" if retry else "approach_wait" if wait else "snapshot_support"
        check = partial(check_live, tmp, program)
        for label, trials in (("controls", cases()), ("recordings", recordings())):
            counts = [len(check(name, rows)) for name, rows in trials]
            print(len(counts), label, sum(counts), "scans")


def full_grids():
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        assemble(out)
        audit = rise_tracking.Audit()
        for name, rows in rise_tracking.recordings():
            frames = verify(out, name, rows, program="rise")
            audit.add(frames)
            for scan, channel, ceiling, neighbor in rise_tracking.remote_cells(rows, frames):
                i = scan - 17
                changed = list(rows[i])
                changed[channel] = THRESHOLD - 1
                trial = rows[:i] + (tuple(changed),) + rows[i + 1:]
                label = f"{name} scan {scan} channel {channel} at {THRESHOLD - 1}"
                altered = verify(out, label, trial, program="rise")
                print("Ceiling", ceiling, "highest neighbor", neighbor, "report", altered[i].report)
        print(audit)
        for name, rows in rise_tracking.controls():
            frames = verify(out, name, rows, program="rise")
            print("Scan 23", frames[6].report)


def check_live(tmp, program, name, rows):
    # Cache by length so every trial runs from reset through its actual last scan.
    out = Path(tmp) / f"{program}-{len(rows)}"
    if not out.exists():
        out.mkdir()
        assemble(out, count=len(rows), names=(program,))
    return verify(out, name, rows, program=program)


def margin():
    from lab.drop_coverage import recordings
    from lab.margin_probe import cases

    with TemporaryDirectory() as tmp:
        check = partial(check_live, tmp, "margin")
        fixed = [len(check(name, rows)) for name, rows in cases()]
        print(len(fixed), "fixed cases,", sum(fixed), "scans")
        held = [len(check(f"{device} {name}/{n}", tuple(f.samples for f in frames)))
                for device in ("a4", "a4lite")
                for kind, name, n, frames, _ in recordings(device) if kind == "held"]
        print(len(held), "held starts,", sum(held), "scans")


def secondary():
    from lab.ids import RECORDINGS
    from lab.local_noise import samples
    from lab.secondary_probe import cases

    with TemporaryDirectory() as tmp:
        check = partial(check_live, tmp, "secondary")
        for name, rows in cases():
            check(name, rows)
        audit = rise_tracking.Audit()
        for name, rows in rise_tracking.recordings():
            audit.add(check(name, rows))
        print(audit)
        raw = pairs = retained = 0
        for name in RECORDINGS:
            rows = [s[-1] for s in samples(name)]
            raw += len(rows)
            for i, frame in enumerate(check(name, rows)):
                if len(frame.report[0]) == 2:
                    pairs += 1
                    trial = check(f"{name} masked {i}", peak_support.masked(rows[i]))
                    retained += len(trial[6].report[0]) == 2
        print(raw, "ordinary scans,", pairs, "pairs,", retained, "pairs retained under masking")


def gentle_center():
    from lab.gentle_center import transfers

    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        for number, phase, rows in transfers():
            assemble(out, count=len(rows), names=("secondary_live",))
            verify(out, f"gentle startup {number} phase {phase}", rows, program="secondary_live")


def gentle_rate():
    from lab.gentle_rate import CUE, transfers

    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        assemble(out, count=1025, names=("secondary_live",))
        for trial in transfers():
            name = f"{trial.unit} startup {trial.startup} gesture {trial.gesture}"
            predictions = verify(out, name, trial.rows, program="secondary_live")
            for i, prediction in enumerate(predictions[CUE:], CUE):
                points, home, cancel = prediction.report
                if home or cancel or len(points) > int(i in trial.contact):
                    raise ValueError(f"{name} unexpected report at scan {i + 17}")


def gentle_holds():
    from lab.gentle_holds import score, transfers
    from lab.live_pairs import RETURN

    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        length = None
        for key, rows, peaks in transfers():
            if length != len(rows):
                length = len(rows)
                assemble(out, count=length, names=("secondary_live",))
            reports = verify(out, f"hold {key}", rows, program="secondary_live")
            print(score(peaks, reports[RETURN:]))


def retry_live(logs):
    from lab.confirmed_retry import cases

    with TemporaryDirectory() as tmp:
        check = partial(check_live, tmp, "retry_live")
        fixed = [len(check(name, rows)) for name, rows in cases()]
        print(len(fixed), "controls,", sum(fixed), "scans")
        for path in logs:
            for i, (_, frames) in enumerate(baseline.starts_from_log(path), 1):
                check(f"{path.name}/{i}", [f.samples for f in frames])


def timing(logs=None, *, margin=False):
    if margin:
        from lab.margin_probe import timing_cases
    else:
        from lab.secondary_probe import timing_cases

    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        program = ("margin" if margin else "secondary") + ("_replay" if logs is None else "_live")
        assemble(out, count=14, names=(program,))
        for name, rows in timing_cases():
            verify(out, name, rows, program=program)
        for path in logs or ():
            for i, (_, frames) in enumerate(baseline.starts_from_log(path), 1):
                rows = [f.samples for f in frames]
                assemble(out, count=len(rows), names=(program,))
                verify(out, f"{path.name}/{i}", rows, program=program)


def main():
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        assemble(out)
        for name, rows in rise_probe.cases():
            verify(out, "rise " + name, rows, program="rise_replay")
        for name, rows in single_probe.cases():
            verify(out, "single " + name, rows, program="single_replay")
        for name, rows in distant_probe.cases():
            verify(out, name, rows, program="distant_replay")
        for name in ("grid-lifts-a4lite", "distant-lifts-a4lite", "distant-movement-a4lite"):
            for n, (_, frames) in enumerate(list(baseline.starts(name))[1::2], 1):
                verify(out, f"{name} round {n}", [f.samples for f in frames])


def rise_sweep():
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        assemble(out)
        for channel in range(140):
            verify(out, f"peak {channel}", rise_probe.peak_boundary(channel), program="rise_replay")


def sweep():
    from lab.nearby import trials

    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        assemble(out)
        for level in (THRESHOLD - 1, THRESHOLD):
            for trial in trials():
                for channel in range(141):
                    name = f"Lite round {trial.number}, channel {channel} at {level}"
                    verify(out, name, trial.pulse(channel, level))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--sweep", action="store_true", help="move one pre-lift pulse across all 141 channels")
    modes.add_argument("--rise-sweep", action="store_true", help="check peak rises at all 140 screen cells")
    modes.add_argument("--full-grids", action="store_true", help="run guarded recovery on complete recordings")
    modes.add_argument("--confirmed-retry", action="store_true", help="check deferred older-grid recovery")
    modes.add_argument("--approach-wait", action="store_true", help="check eight-scan clear reference retention")
    modes.add_argument("--snapshot-support", action="store_true", help="check older-grid support in isolation")
    modes.add_argument("--snapshots", action="store_true", help="verify quiet snapshots and original reports")
    modes.add_argument("--margin-timing", action="store_true", help="check the paused lift timing probe")
    modes.add_argument("--margin", action="store_true", help="check paused lift margins and weak neighbors")
    modes.add_argument("--secondary", action="store_true", help="check separate support on recovered peaks")
    modes.add_argument("--secondary-timing", action="store_true", help="check the fixed-grid timing probe")
    modes.add_argument("--gentle-holds", action="store_true", help="check sustained center holds")
    modes.add_argument("--gentle-rate", action="store_true", help="check full-rate gentle tap transfers")
    modes.add_argument("--gentle-center", action="store_true", help="check the sparse gentle hold transfers")
    modes.add_argument("--retry-live", nargs="*", type=Path, metavar="LOG",
                       help="check live retry decisions on controls and optional recordings")
    modes.add_argument("--margin-live", nargs="*", type=Path, metavar="LOG",
                       help="check live paused corrections on control grids and optional recordings")
    modes.add_argument("--secondary-live", nargs="*", type=Path, metavar="LOG",
                       help="check the live probe on control grids and optional full-grid logs")
    args = parser.parse_args()
    if args.confirmed_retry or args.approach_wait or args.snapshot_support:
        snapshot_support(wait=args.approach_wait, retry=args.confirmed_retry)
    elif args.snapshots:
        snapshots()
    elif args.gentle_holds:
        gentle_holds()
    elif args.gentle_rate:
        gentle_rate()
    elif args.gentle_center:
        gentle_center()
    elif args.secondary_live is not None:
        timing(args.secondary_live)
    elif args.secondary_timing:
        timing()
    elif args.margin_timing:
        timing(margin=True)
    elif args.retry_live is not None:
        retry_live(args.retry_live)
    elif args.margin_live is not None:
        timing(args.margin_live, margin=True)
    elif args.margin:
        margin()
    elif args.secondary:
        secondary()
    elif args.full_grids:
        full_grids()
    elif args.rise_sweep:
        rise_sweep()
    elif args.sweep:
        sweep()
    else:
        main()
