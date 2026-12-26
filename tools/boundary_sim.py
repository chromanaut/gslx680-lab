"""Optional QEMU check of calibration, publication and the GPIO decision on quiet inputs."""

import json
from pathlib import Path
import struct
import subprocess
from tempfile import TemporaryDirectory
import time

from lab import baseline, boundary, boundary_model as model
from lab.coordinates import THRESHOLD
from lab.paths import ROOT
from lab.recovery import CLOSED


def assemble(out, *, names=("boundary", "boundary8", "boundary_pair", "boundary_second")):
    # Only the temporary copies see simulated registers, a moving index and
    # a latch for the transient GPIO assertion. Never package these images.
    fw = ROOT / "firmware"
    source = (fw / "independent.s").read_text().replace("0xff0", "0x010")
    # Check the PSR explicitly. The simulator need not reproduce the
    # physical register alias observed on the A4.
    if source.count(".text\n") != 1 or source.count("    mov -1, %l7") != 1:
        raise ValueError("unexpected startup layout for the window test")
    source = source.replace(".text\n", """.text
    rd %psr, %g5
    or %g5, 3, %g5
    wr %g5, 0, %psr
    nop
    nop
    nop
    rd %psr, %g5
""")
    source = source.replace("    mov -1, %l7", """    rd %psr, %g4
    xor %g5, %g4, %g4
    cmp %g4, 3
    bne sim_done
    nop
    mov -1, %l7""")
    source = source.replace("wait_index:\n", 'wait_index:\n.include "boundary_sim.inc"\n')
    (out / "independent.s").write_text(source + "\nsim_done:\n    ba sim_done\n    nop\n")
    coords = (fw / "coordinates.inc").read_text()
    pulse = "    mov 1, %o0\n    st %o0, [%i7 + 0x20]"
    (out / "coordinates.inc").write_text(coords.replace(pulse, pulse + "\n    st %o0, [%i7 + 36]"))
    for name in names:
        subprocess.run(["llvm-mc", "-triple=sparc", "-filetype=obj", "-I", fw,
                        fw / f"{name}.s", "-o", "sim.o"], cwd=out, check=True)
        subprocess.run(["llvm-objcopy", "-O", "binary", "-j", ".text", "sim.o", f"{name}.text"],
                       cwd=out, check=True)


def qmp(process, command, **kwargs):
    print(json.dumps({"execute": command, "arguments": kwargs}), file=process.stdin, flush=True)
    for line in process.stdout:
        reply = json.loads(line)
        if "return" in reply:
            return
        if "error" in reply:
            raise RuntimeError(reply["error"])
    raise RuntimeError("QEMU exited prematurely")


def simulate(out, trial):
    start = 2 * trial.samples + 1
    inputs = [trial.strength if trial.offset <= i < trial.end else
              trial.again if model.REPEAT <= i < model.REPEAT + 4 else 0
              for i in range(-16, model.REPORTS)]
    image = "boundary8" if trial.samples == 8 else "boundary"
    if trial.method == "paired":
        image = "boundary_pair"
    elif trial.method == "second":
        image = "boundary_second"
    code = (out / f"{image}.text").read_bytes()
    if len(code) > 0xc00:
        raise ValueError("code overlaps input table")
    table = struct.pack(">40i", *inputs)
    (out / "sim.bin").write_bytes(code.ljust(0xc00, b"\0") + table)
    return record(out, start, model.REPORTS, trial, table)


def record(out, start, count, trial, table=None, *, shifts=False, history=False, slots=False,
           snapshots=False, fixed_snapshots=False, active_stride=0):
    cmd = ["qemu-system-sparc", "-M", "none", "-cpu", "LEON3", "-m", "32M",
           "-display", "none", "-nic", "none", "-qmp", "stdio",
           "-device", "loader,file=sim.bin,addr=0,cpu-num=0,force-raw=on"]
    with subprocess.Popen(cmd, cwd=out, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
        try:
            qmp(proc, "qmp_capabilities")
            for _ in range(100):
                time.sleep(.01)
                qmp(proc, "pmemsave", val=0x100000 + start * 32, size=count * 32, filename="reports")
                records = list(struct.iter_unpack(">8I", (out / "reports").read_bytes()))
                if records[-1][4] == start + count - 1:
                    break
            else:
                raise RuntimeError(f"simulation stalled on {trial}")
            if snapshots:
                qmp(proc, "pmemsave", val=0x400000 + start * 576, size=count * 576, filename="snapshots")
            if active_stride:
                qmp(proc, "pmemsave", val=0x500000 + start * active_stride, size=count * active_stride,
                    filename="active")
            if fixed_snapshots:
                qmp(proc, "pmemsave", val=0x2a40, size=count * 4, filename="phases")
                qmp(proc, "pmemsave", val=0x3600, size=14 * 284, filename="snapshot_table")
            if slots:
                qmp(proc, "pmemsave", val=0x5400, size=8 * 320, filename="slots")
            if history:
                stride = 141 * 4
                qmp(proc, "pmemsave", val=0x300000 + start * stride, size=count * stride, filename="history")
            if shifts:
                qmp(proc, "pmemsave", val=0x3000, size=141 * 4, filename="shifts")
            if table is not None:
                qmp(proc, "pmemsave", val=0xc00, size=len(table), filename="readback")
                if (out / "readback").read_bytes() != bytes(b ^ 255 for b in table):
                    raise ValueError("simulation failed input readback")
            return records
        finally:
            if proc.poll() is None:
                qmp(proc, "quit")


def verify(trial, records):
    estimate = {"mean": baseline.bank_mean, "paired": baseline.paired_mean, "second": baseline.second_lowest}
    expected = model.residuals([(0,) * 21] * 96, trial.samples, trial.offset, trial.strength, trial.again,
                               estimate=estimate[trial.method], sustained=trial.sustained)
    previous = closed = False
    for scan, (words, value) in enumerate(zip(records, expected, strict=True), trial.samples * 2 + 1):
        down = value >= THRESHOLD
        closed = closed or down
        header = (scan << 16) | 0x8000 | down
        status = ((CLOSED if closed else 0) << 16) | max(0, value)
        point = (1 << 28) | ((896 - 480) << 16) | 352 if down else 0
        if words != (header, point, 0, 0, scan, header, status, int(previous or down)):
            raise ValueError(f"{trial}, scan {scan}: simulated report, status or GPIO mismatch")
        previous = down
    return model.responses(expected)


if __name__ == "__main__":
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        assemble(out, names=("combined",))
        (out / "sim.bin").write_bytes((out / "combined.text").read_bytes())
        for scan, words in enumerate(record(out, 65, 24, "combined window 3 startup"), 65):
            header = (scan << 16) | 0x8000
            if words != (header, 0, 0, 0, scan, header, 0, 0):
                raise ValueError(f"unexpected idle report or interrupt after window 3 startup at {scan}")
        print("Combined selected window zero and delivered 24 clear reports")
        assemble(out)
        trials = list(dict.fromkeys(t for mode in boundary.MODES for t in boundary.schedule(mode)))
        # Simulation only. Exercise both signs immediately around the cutoff.
        trials.extend(boundary.Trial(8, value, -4, "paired") for value in (-65, -64, 64, 65))
        # One low per bank must be ignored. A third low biases one bank.
        trials.extend(boundary.Trial(8, -800, -n, "second", True) for n in (1, 2, 3))
        for trial in trials:
            print(trial, verify(trial, simulate(out, trial)))
        print(f"{len(trials)} cases matched the model")
