"""Run packed reader candidate instructions unchanged in QEMU with simulated scan registers."""

import argparse
from pathlib import Path
import select
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory

from lab import confirmed_retry, delivery, multi
from lab.distant_probe import grid
from tools import images, reader_candidate as candidate


HOST = 0xff060000
INDEX = 0xff050048
GPIO = 0xff000020
BUFFERS = (0x60c0, 0x5f80)  # even index selects B, odd selects A


class Simulator:
    """Small subset of QEMU's GDB protocol over private pipes. No network listener."""

    def __init__(self, proc):
        self.proc = proc
        self.command("?", "T05")
        # Enable individual registers in the QEMU stub (SPARC32 PSR 65, PC 68).
        self.command("qSupported:qXfer:features:read+")
        self.command("qXfer:features:read:target.xml:0,800")

    def command(self, request, expected=None):
        packet = f'${request}#{sum(request.encode()) & 255:02x}'
        self.proc.stdin.write(packet.encode())
        self.proc.stdin.flush()
        data = bytearray()
        while len(data) < 5 or data[-3] != ord("#"):
            if not select.select([self.proc.stdout], [], [], 5)[0]:
                raise TimeoutError(f"QEMU stalled on {request[:20]}")
            chunk = self.proc.stdout.read(4096)
            if not chunk:
                raise RuntimeError("QEMU exited")
            data.extend(chunk)
        payload = data[2:-3]
        if data[:2] != b"+$" or sum(payload) % 256 != int(data[-2:], 16):
            raise ValueError("bad QEMU reply")
        self.proc.stdin.write(b"+")
        result = payload.decode()
        if expected is not None and not result.startswith(expected):
            raise ValueError(f"{request[:20]}: unexpected QEMU reply {result}")
        return result

    def read(self, address, size):
        data = bytes.fromhex(self.command(f"m{address:x},{size:x}"))
        if len(data) != size:
            raise ValueError(f"short read at {address:x}")
        return data

    def write(self, address, data):
        self.command(f"M{address:x},{len(data):x}:{data.hex()}", "OK")

    def resume(self, *, step=True):
        if step:
            self.command("s", "T05")  # step off the previous execution breakpoint
        self.command("c", "T05")
        return int(self.command("p44"), 16)

    def start(self, symbols):
        self.wait = symbols["wait_index"]
        self.high = symbols["pulse"] - 4  # after the high store, before the delay loop
        for pc in (self.wait, self.high, symbols["stopped"]):
            self.command(f"Z1,{pc:x},4", "OK")
        psr = int(self.command("p41"), 16)
        self.command(f"P41={psr | 3:08x}", "OK")
        if int(self.command("p41"), 16) & 31 != 3:
            raise ValueError("could not seed window three")
        # Exercise reset with stale snapshot, reference and correction state.
        self.write(0x2800, b"\xa5" * 0xb00)
        if self.resume(step=False) != self.wait or int(self.command("p41"), 16) & 31:
            raise ValueError("did not enter scan loop in window zero")

    def advance(self, scan, samples=None):
        index = (scan + 2) % 4  # two discarded index changes before scan one
        if samples is not None:
            # Each even channel is in the low halfword of a big-endian word.
            cells = (*samples, 0)
            self.write(BUFFERS[index % 2], struct.pack(">142H", *(cells[i ^ 1] for i in range(142))))
        self.write(INDEX, struct.pack(">H", index))
        pc = self.resume()
        pulse = pc == self.high
        if pulse:
            if self.read(GPIO, 4) != struct.pack(">I", 1):
                raise ValueError(f"missing IRQ assertion at scan {scan}")
            pc = self.resume()
        if pc != self.wait or self.read(GPIO, 4) != bytes(4):
            raise ValueError(f"scan {scan} stopped or IRQ stayed high")
        return pulse


def baseline(scan):
    # Distinct channels and banks. One outlier below the intended second-lowest value.
    return tuple(16000 + 1000 * (scan % 2) + c for c in range(141))


def calibration(scan):
    offsets = (-300, 0, 51, 72, 83, 180, 120, 90)
    return [x + offsets[((scan - 1) // 2 + c) % 8] for c, x in enumerate(baseline(scan))]


def calibrate(sim):
    for scan in range(-1, candidate.BASELINE + 1):
        samples = calibration(scan) if scan > 0 else None
        if sim.advance(scan, samples) or sim.read(HOST + 48, 8) != bytes(8):
            raise ValueError(f"early startup signal on scan {scan}")
    for bank, address in enumerate((0x4e80, 0x5100)):
        if sim.read(address, 564) != struct.pack(">141I", *(8 * v for v in baseline(1 - bank))):
            raise ValueError(f"incorrect second-lowest calibration for bank {bank}")


def verify(out, symbols, name, rows, *, signature=candidate.SIGNATURE, silent=False):
    cmd = ["qemu-system-sparc", "-M", "none", "-cpu", "LEON3", "-m", "4G", "-S",
           "-display", "none", "-nic", "none", "-gdb", "stdio", "-device",
           "loader,file=reader.text,addr=0,cpu-num=0,force-raw=on"]
    with subprocess.Popen(cmd, cwd=out, stdin=subprocess.PIPE, stdout=subprocess.PIPE, bufsize=0) as proc:
        try:
            sim = Simulator(proc)
            sim.start(symbols)
            calibrate(sim)
            pairs = zip(rows, confirmed_retry.predictions(rows), strict=True)
            for scan, (row, expected) in enumerate(pairs, candidate.BASELINE + 1):
                # Fixed-input probes must generate their own deltas on a quiet panel.
                samples = baseline(scan)
                if "FIXED_INPUT" not in symbols:
                    samples = [v + d for v, d in zip(samples, row, strict=True)]
                pulse = sim.advance(scan, samples)
                host = sim.read(HOST, 56)
                if (struct.unpack_from(">II", host, 48) != (signature, scan)
                        or multi.decode(struct.unpack_from(">6I", host)) != (scan, expected.report)
                        or pulse != (expected.pulse and (not silent or bool(expected.report[0])))):
                    raise ValueError(f"{name} scan {scan}: signature, heartbeat, report or IRQ mismatch")
        finally:
            proc.kill()
    print(name, len(rows), "scans matched")


def single_clear(out, symbols):
    rows = delivery.single_grids()
    verify(out, symbols, "reader", rows)
    for name, signature in (("single_clear", 0x47534c63), ("single_clear_missing", 0x47534c64)):
        images.assemble(out, name)
        shutil.copyfile(out / f"{name}.text", out / "reader.text")
        listing = subprocess.check_output(["llvm-nm", "-a", out / f"{name}.o"], text=True)
        fields = (line.split() for line in listing.splitlines())
        labels = {parts[2]: int(parts[0], 16) for parts in fields if len(parts) == 3}
        if "FIXED_INPUT" not in labels:
            raise ValueError(f"{name} must use fixed inputs")
        verify(out, labels, name, rows, signature=signature, silent=name.endswith("_missing"))


def protocol():
    # A point equidistant from both IDs must cancel. Repeat with Home held.
    return [grid(contact=points) for points in (
        (), (140,), (), (), (60, 62), (62,), (), (60, 62), (61,), (), (),
        (60, 62, 140), (61, 140), (140,), (), (),
    )]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--single-clear", action="store_true", help="check the reader and both delivery probes")
    group.add_argument("--all", action="store_true", help="run all fixed controls and 95 full-grid recordings")
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        out = Path(tmp)
        packed, symbols = candidate.build(out)
        (out / "reader.text").write_bytes(candidate.decode(packed))
        if args.single_clear:
            return single_clear(out, symbols)
        verify(out, symbols, "protocol", protocol())
        cases = confirmed_retry.cases() if args.all else confirmed_retry.timing_cases()
        counts = [len(protocol())]
        for name, rows in cases:
            verify(out, symbols, name, rows)
            counts.append(len(rows))
        if args.all:
            from lab.abrupt_retry import recordings

            for device in ("a4", "a4lite"):
                for _, name, n, frames in recordings(device):
                    verify(out, symbols, f"{device} {name}/{n}", [f.samples for f in frames])
                    counts.append(len(frames))
        print(len(counts), "starts,", sum(counts), "post-calibration scans matched")


if __name__ == "__main__":
    main()
