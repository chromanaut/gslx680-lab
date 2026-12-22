"""Optional QEMU verification of recovery, finger IDs and GPIO decisions."""

from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from lab import baseline, distant_probe, multi, rise_probe, single_probe
from lab.coordinates import THRESHOLD
from lab.distant_recovery import Distant
from lab.paths import ROOT
from lab.peaks import screen
from lab.single_recovery import Single
from lab.tracking import assign
from tools import boundary_sim


def assemble(out):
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
    source = source.replace("BASELINE_SCANS + 24", "BASELINE_SCANS + 1025")
    (out / "boundary_sim.inc").write_text(source.replace("fake_index:", "fake_index:" + fill))
    boundary_sim.assemble(out, names=("distant", "distant_replay", "single_replay", "rise_replay"))


def verify(out, name, rows, *, program="distant"):
    # Even channels occupy the low half of each big-endian SPARC word.
    single = program in ("single_replay", "rise_replay")
    if program.endswith("_replay"):
        base = 0x1000
        raw = b"".join(struct.pack("<142h", *row, 0) for row in rows)
        rows = rows + (rows[-1],) * (1025 - len(rows))
    else:
        base = 0x200000
        raw = b"".join(struct.pack("<142H", *(0xaaaa + x for x in row), 0) for row in rows)
    code = (out / f"{program}.text").read_bytes()
    if len(code) > base:
        raise ValueError("simulator code overlaps fixed inputs")
    inputs = b"".join(struct.pack(">I", word) for (word,) in struct.iter_unpack("<I", raw))
    (out / "sim.bin").write_bytes(code.ljust(base, b"\0") + inputs)
    records = boundary_sim.record(out, 17, 1025, name, shifts=True)
    model = (Single if single else Distant)(tuple(range(141)), 16)
    active = False
    previous = {}
    for scan, (row, words) in enumerate(zip(rows, records, strict=True), 17):
        values = [x + y for x, y in zip(row, model.shift, strict=True)]
        if single:
            result = model.report(scan, row)
            extra = program == "rise_replay" and result.screen and not result.ordinary
            if model.paused and not extra:
                values = row
        else:
            model.step(scan, row)
        _, points = screen(values)
        ids = assign(previous, points)
        previous = {} if ids is None else dict(zip(ids, points, strict=True))
        home = values[140] >= THRESHOLD
        report = sorted(previous.items()), home, ids is None
        status = model.state << 16 | max(0, max(values[:140]))
        pulse = bool(active or points or home)
        if multi.decode(words[:6]) != (scan, report) or words[6:] != (status, pulse):
            raise ValueError(f"{name} scan {scan}: report, status or GPIO mismatch {words} vs {report, status, pulse}")
        active = bool(points or home)
    if (out / "shifts").read_bytes() != struct.pack(">141I", *model.shift):
        raise ValueError(f"{name}: final correction mismatch")
    print(name, len(rows), "scans matched")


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
    args = parser.parse_args()
    if args.rise_sweep:
        rise_sweep()
    elif args.sweep:
        sweep()
    else:
        main()
